# Match Day II (Ocean, 1987, 48K; Jon Ritman, Bernie Drummond) - engine `match_day_2`

Techniques: `detect.pacing-structure`, `detect.gameplay-screen-readers`, `patch.xor-shadow`, `patch.pace-limiter`, `patch.whole-altrom-image`, `patch.restore-speed`, `patch.preserve-r`, `verify.update-locked-pace`

## Next session
Stage: 4 (hardware)   State: 1.0 published 2026-11-30 (as tested); 1.1 (solid players) built, verified and
stamped 2026-11-30, test copy in "/home/jon/nxc-test/Match Day II 1.1 test"; not on hardware
Inputs (private, nexclash-upstream/reference-local/match_day_2): the Ocean .tap, match_day_2.z80 (the tape loaded),
matchdy2-start.z80, four recordings, the archive .pok, match_day_2_nxc.pok (MD5s below)
Branch: add-match-day-2   Commit: the maintainer's   Checks: selftest --game match_day_2 --verify --stamp, doccheck,
JNext pace / flicker / soak
Pending user answers: the owner's play of 1.1
Start with: the owner's 1.1 and hardware notes
Read: "Design", "Build", "Verification", "Hardware checklist" below
Open: hardware; flicker warns 18 out-of-step frames while scrolling (below)

## Inputs
| Private reference file | Bytes | MD5 |
|---|---:|---|
| Match Day II (1987)(Ocean).tap (the Ocean original, = the 2011 Super Collection .Tap; the .nxc target) | 41,697 | 5bc9cf45db398bbaaf94425bad836668 |
| match_day_2.z80 (`tap2sna.py --start 41052` of the .tap: the tape loaded, PC at RANDOMIZE USR 41052; the record's snapshot) | 33,302 | 632999640fb999ab04a9326708117487 |
| matchdy2-start.z80 (the stage 0 recording's start, the options menu; graphics built: the atlas source) | 41,110 | 6d127f31304ee4cc720fbcdbc64c873a |
| matchdy2.rzx (stage 0: a 1-player match, 11-0, both halves, full time, the main menu) | 90,498 | 0a5f59468ee3e15ddebf7259bb3a9a8d |
| match_day_2_boot.rzx (made here from match_day_2.z80: joystick menu, a 1-player match on the green pitch, the computer scores 4, the pause menu, QUIT MATCH) | 401,300 | 0de92feaca154b1a805fe7b66a585444 |
| match_day_2_twin_pause.rzx (from matchdy2-start.z80: options, colour scheme to green, a twin-player match, the pause menu twice, the computer scores, QUIT MATCH) | 647,817 | a5ea6331f0c93da57422287240369a5e |
| match_day_2_cup_league.rzx (from matchdy2-start.z80: team names (RITMAN UTD renamed NEXT UTD), colour schemes, a whole cup and a whole league computer v computer, unattended) | 9,193,589 | 88e6d05083913ac5b7d3fa7c2b6d16e7 |
| Match Day II (1987)(Ocean Software).pok (the archive cheats, 2 entries) | 87 | 54c144772c4c35b2e88f1e31ad10321b |
| match_day_2_nxc.pok (the menu's 3 cheats with their original bytes) | 166 | b589934c58703402dd01595b4f7bee0e |

The tape (stage 0 intake): BASIC (CLEAR 30000, LOAD "" SCREEN$, LOAD "" CODE, RANDOMIZE USR 41052), the SCREEN$
(block at offset 191, data at 194), CODE 34,565 bytes at 0x78FB. The player graphics are packed on tape and built
after the joystick menu (0x96F3, 0xA702 LDDR, frames 189-195 from the load), so the stage 0 start state differs from
the tape in 10,277 bytes: too many to carry in a .nxc. The build therefore starts where the tape leaves the game
(match_day_2.z80) and boots into the joystick menu like the original; `nxc make` takes 34,857 bytes from the tape
and carries 183 (9 sites).

## Facts
- 48K. The loader state: IM 1, I = 0x3F, SP 0x7519; the game sets SP 0xFFF4, then IM 2 with I = 0x39: the vector
  0x39FF reads FF FF from the ROM, 0xFFFF holds JR to 0xFFF4: JP 0xA707. The game reads the ROM only at 0x0000 (the
  JR's displacement) and 0x39FF-0x3A00, and runs none of it (whole recording).
- Pacing (card detect.pacing-structure): the main loop (0xA0B0-0xA124) runs the logic once a pass and waits at 0xA142
  until 2 interrupts have passed since the last (25 Hz; a busy pass overruns and the game slows: 18.8 passes a second
  in play), then at 0xA0D3 until the draw it asked for has been taken. The interrupt handler 0xA707 runs the draw pass
  0xADF6 (when 0xA159 bit 0 asks) and the sound driver 0xAAC8 (a beeper tone loop at 0xACB9), with EI early: a nested
  interrupt takes the short entry 0xA749 (0xA708 re-entry pointer), which counts in 0xA706, and the handler repeats
  the sound driver once per count (catch-up). A draw pass takes about 71,000 T (the beam-racing waits at 0xAE7F
  included): about a quarter of interrupts nest.
- The draw pass: 20 object records of 27 bytes at 0xA24A: 0 the ball's shadow, 1-4 the kickometer markers over the
  controlled player (types 254 / 255; record 4 is drawn twice one row apart for player 2 in twin mode, IX+2 bit 4,
  set at 0xA558), 5 the ball, 6-19 the 14 players (IX+0 bit 7 = team 2; 0xA358 and 0xA3DF the keepers). Each is drawn
  by 0xB33E: XOR off at the stored position, XOR on at the new one (0xB405 into the unrolled chain 0xB486-0xB55D,
  self-modified RET at 0xB41F), and for team 2 the cells' ink painted with 0xA76C (0xB459-0xB47A, a masked write).
  The record keeps what is on the screen: IX+1 bit 0 drawn, IX+21/22 graphic, IX+23/24 screen address of the first
  column's bottom row, IX+25 columns, IX+26 rows.
- Graphics (0xA808 picks them): players types 4-45 (16 x 26), keepers 128-141 (up to 27 x 27), ball 3 (two phases),
  shadows 0-2, markers 254 / 255 (kickometer levels); each in 4 shifts, every shift exactly the unshifted image moved
  2, 4 or 6 pixels (checked at build time). The keepers' graphics are mirrored in place when the play turns to the
  other goal (0xB0B0 CPLs the flag 0xB0AF, then 0xAA3A swaps them; 15 times in matchdy2.rzx): M(x) = B(W - 7 - x).
- Colours: the colour scheme (KEYS AND OPTIONS > COLOUR SCHEME, six schemes, table 0xA76D) sets 0xA76B = the pitch
  attribute (team 1's ink, the pitch paper, BRIGHT) and 0xA76C = team 2's ink. Team 1 never paints: its players show
  in the pitch ink. Team 2 paints its ink over the lines in its cells: the clash. The ball, shadow and markers paint
  nothing: they take the cell's ink.
- Screen readers (card detect.gameplay-screen-readers): every read of a figure byte is the plotter's own XOR or the
  team-2 paint's masked read; no collision or logic reads the screen (stage 0, 27,011 frames). The screen clear
  0xA6E5 (from 0xA762) and the attribute fill 0xA7AF (0xA7A8) are the only non-XOR writers over figure bytes; every
  other writer over a figure is XOR (pitch lines 0xB879, goals and nets 0xB23A-0xB27E, 0xEDCF-0xF0F9).
- Other screens: the goal, half time and full time black out the attributes (0xA7A8 with scheme 1), clear the screen
  and reset the drawn flags (0xA466) before the next draw; the pause menu (H) and the colour-scheme menu draw no
  objects through the pass.
- R is read only at 0xDF7B (LD A,R), which is never run (the recordings); kept anyway (card patch.preserve-r).

## Shared code and graphics with Match Day (checked by bitmap)
None to reuse. The code shares a 23-byte and a 12-byte run (stage 0); the plotter, records and addresses differ.
Match Day II's 42 player frames are 16 x 26 against Match Day's 28-row frames; no image equals one of Match Day's. The owner's choices carry over (below).

## Design (Match Day's choices carried over; the rest accepted by the owner 2026-11-30)
1. Sprites: every object the draw pass draws (players, keepers, ball, shadow, kickometer markers). The pitch, lines,
   goals, nets, crowd, score, clock, menus and the colour-scheme menu's two figures stay on the ULA.
2. Colours by role from the game, live (Match Day: STRIP / SOCKS from IX+0x0E / 0x0F): team 1 = 0xA76B's ink, team 2
   = 0xA76C's ink, with 0xA76B's BRIGHT; the colour-scheme menu keeps working. One colour a team: the original has one
   ink a cell, no strip and socks.
3. Solid players (Match Day: "pitch green, opaque"; 1.1, the owner's ask after playing 1.0): the paper with ink left
   and right in its row and above and below in its column (`solid_mask`), in 0xA76B's paper; the gap between the
   legs stays open. 1.0 filled only enclosed paper (`matchday.enclosed_mask`); the outlines are open, so 1,956 of
   3,763 such pixels (all 42 player frames, 13 of 14 keepers) showed lines through. No outlines.
4. The ball, its shadow and the markers in the pitch ink: white on the four dark or green schemes (Match Day's white
   ball), black on the white pitch and the green pitch with black lines, where white would vanish.
5. Depth (Match Day's rule): the shadow behind all; players and the ball by their bottom row, lower in front, the ball
   by its shadow's row; the markers in front of all.
6. Pace: ORIGINAL. Standing rules: the loading picture while patching, the archive cheats checked and offered off,
   a new cheat.

## Feasibility
- The pass's screen writes are display-only (above), so the pass can run unchanged with its writes sent elsewhere:
  MMU slot 2 on a trash page while it runs (card patch.xor-shadow: the trash is the shadow, never shown). Every
  register and game byte stays the original's except A at the pass's exit (it held trash data), which is dead:
  0xA72D CALLs 0xAAC8, whose only target 0xAB8A loads A first (0xAAC9 is never written).
- The trash page holds a copy of 0x5B00-0x5FFF under its screen: the pass reads keeper graphics at 0x5F24-0x5FFF
  through slot 2; when the keepers turn, the copy is stale, which only changes the trash and the dead A.
- Pace: the hooks add the commit (about 20,000 T at 28 MHz a pass) and, sending screen writes off bank 5, take away
  the contention of the pass's screen accesses (JNext, from the VHDL, contends bank 5 only). Measured: the pass at
  3.5 MHz with the commit, +1.56% (JNext). With the shared limiter (card patch.pace-limiter): the pass at 28 MHz in a
  game-routine window, target = its 28 MHz time x K / 16, the commit nested (its time repaid from the window), the
  hooks' 3.5 MHz parts added as debt; K = 99 from JNext (96: -1.12%, 104: +1.56%).
- DMA / DDMA (docs/DDMA.md): the patterns are a fixed atlas uploaded once at start-up (16 KB OTIR, about 5 frames at
  3.5 MHz, before the game); a pass writes about 40 sprite attributes (200 bytes) through port 0x57, which a DMA
  would not shorten (the bytes are computed one by one). CPU route only, no core requirement.

## Build (asm/match_day_2_hooks.asm, nexclash/match_day_2.py, docs/profiles/match_day_2.json)
- Sites (original bytes checked): 0xA72A `CALL C,0xADF6` -> `CALL C,h_draw`; 0xA762 `LD HL,0x4000` -> `JP h_cls`;
  0xA7A8 `PUSH AF / CALL 0xA7F5` -> `JP h_col` (0xA7AB left: an interior).
- h_draw (alt ROM image 1, 0x3A08, after the vector bytes): the pass's return address swapped for h_commit (no
  extra stack), the caller's speed latched, 28 MHz, the pace window opened, R set as the original's, slot 2 on the
  trash page (26), JP 0xADF6. h_commit: slot 2 back, the state page (21) at slot 3, the commit (nested in the
  window), the caller's speed back, the wait, R set, JP 0xA72D.
- The commit (state page code at 0x6000): palette blocks rewritten when 0xA76B / 0xA76C change (block 0 team 1,
  1 team 2, 2 ball / shadow / markers; index 1 ink, 2 the pitch paper); per object its bottom row and depth key; a
  stable insertion sort of the order kept from the last commit; per drawn object its graphic address looked up in a
  hash table (page 27, or page 30 when the keepers face the other way: 2,048 slots, MUL D,E hash, at most 2 extra
  probes over 742 addresses) to an atlas image and its pixel offset; its tiles out through port 0x57 (4-bit sprites,
  X mirror where a tile shares a pattern); the sprites past the last one hidden; the sprite layer on (NR 0x15).
- The atlas (built from matchdy2-start.z80's graphics, the record input): 72 images, 8 drawn-twice marker images,
  14 keeper images facing the other way (the same patterns mirrored), 121 of 128 4-bit patterns (1 ink, 2 solid
  paper), bank 14; setup uploads it. Hooks never upload patterns at run time (1.1 changed only pattern bytes).
- h_cls / h_col: the sprite layer off (NR 0x15), R kept, at the caller's speed.
- Tail: the converter's, 0x74D3-0x7508 (below SP in the loader state; the game builds player graphics there before
  reading them). Printer buffer kept (keep_printer_buffer).

## Verification (selftest --game match_day_2 --verify --stamp)
- Every recording, at every site: the original and the patched code from the same state to the same point (the
  pass: 0xA72D; the pace wait stubbed as a RET: it is real time, measured in JNext); every register with R (A excepted
  at 0xA72D, dead), all RAM but the dead stack, the screen: the original's pass writes only figure XORs and team-2
  ink (attributes: ink bits only), the patched pass writes no ULA byte; the commit against the ORIGINAL plotter 0xB3F3
  run per drawn object on a blank screen (the sprites' ink per palette block = its pixels; the cell paint left out:
  in the top two cell rows it paints the bottom pixel rows, an original glitch); the commit's
  attributes, order, mirror, palette and hidden tail against its model; each player with every tile shown: its
  paper pixels = `solid_pixels` of its own ink (pixel sets, apart from the build's rule); the figure layer (the original's screen deltas
  since the last clear) = XOR of the drawn objects' images; every hide leaves the sprite layer off; no jump into a
  patched instruction.
- Unit cases: every graphic address in the atlas at a free position, at the left edge (clipped columns), the right
  edge, the top and the bottom row, both keeper facings, the markers drawn twice; all 20 objects at once; fewer after
  more; a reversed kept order; all six colour schemes; the commit at four CPU speeds; both hides from recorded states
  with every sprite shown at four speeds (hooklib.hide_cases); the every-site clock matrix (hooklib.every_site).
  Negative controls, each caught: the pass not on the trash page, no commit, each hide skipped (2), the sprite layer
  never on, R one off after the pass, the keepers always facing one way, the markers never drawn twice, the screen
  clear site not applied, players see-through, 1.0's enclosed fill.
- ROM paths (the boot recording, from the record's snapshot): every ROM byte the game uses as recorded; the tail never
  read before written (the others start from matchdy2-start.z80, not this build's boot).
- Full run (`auto`, four recordings, 2026-11-30, 1.1; plain 18789c67, sprites 2feebffe after the automap stub):
  match_day_2_boot.rzx 7,761 frames, 2,652 passes (43,291 sprites, 2,182,881 pixels against the original plotter,
  18,665 players' paper against the solid model), 10 clears, 15 fills; matchdy2.rzx 27,011 frames, 10,064 passes
  (171,418 / 8,357,569 / 74,601), 19 / 32; match_day_2_twin_pause.rzx 8,795 frames, 3,456 passes (53,411 / 2,426,526
  / 23,811), 11 / 14; match_day_2_cup_league.rzx 13,496 frames, no pass, 199 / 199: all IDENTICAL. Unit cases 2,030
  pass (left edge 610, free position, right edge, top and bottom row 332 each, markers twice 35, hides 32, every-site
  12, the rest above); negatives 11 of 11; ROM paths: 3 ROM bytes, as recorded, the tail never read before written.
- Stamped run (`selftest`, 2026-11-30): SELFTEST PASSED, the full run above.

## Play checks (JNext 1.3.5 headless, docs/CHECKS.md; profile checks/md2-play.json in the session scratch)
- Pace (`python -m nexclash.pace`, probe 0xA0D9 the main loop's pass, start keys to a 1-player match with kick-off
  presses, input keyed to updates; lockstep on the scores, clock and ball): K = 99: -0.25% over 600 updates (quiet
  -0.13%, busy -0.39%, worst window +1.32%), lockstep to 600, seed 1; +0.16% over 200 updates, seed 2 (lockstep to
  201: then a kick's height differs, Lessons). Beeper writes per update equal; 50 interrupts a second in both.
- Without the limiter (the pass at 3.5 MHz, the commit added): +1.56%, quiet +2.27% (the control the limiter fixes).
- 1.1 (2feebffe, seed 1): -0.25% over 600 updates, lockstep to 600, as 1.0. OverSpec first (a scenario with a
  hit-counted breakpoint on 0xA0D9): no pace, its keys are timed by frames (Lessons); the meter drives JNext only.
- Flicker (`python -m nexclash.flicker`, frames 2000-2299 of play, K = 99): 0 figures vanished, 0 one-frame
  transients, 0 attribute flashes (the original: 19 frames of team-2 ink flashing in 147 cells, gone); 1.47 picture
  changes a pass (the original 2.96); WARNING 18 frames out of step: while the pitch scrolls the sprites move a frame
  before the lines (lines redrawn in the main loop, figures in the next pass; the original staggers too) -> checklist.
- Soak (`python -m nexclash.soak`, 15 emulated minutes each against the plain build, seed 1): no freeze, loop or
  crash; 525 distinct pictures of 1,801 (the original 560); both play the first half (the computer scores 5 and 6)
  and wait at the half-time menu (the profile never answers it), no sprite left over the menu.
- OverSpec offscreen from the .nxc's menu (1.0 and 1.1): menu, loading picture while patching, SELECT JOYSTICK, play.

## Cheats (archive .pok and code; each checked with and without, free runs from the loader state with random play)
| Menu name | POKEs (original) | Check (9,000 frames, the same random keys) |
|---|---|---|
| Team 1 starts on 90 goals | 47965=144 (0), 48574=144 (0) | the match starts 90-0; the computer's 4 goals as without: 90-4 |
| Team 2 starts on 90 goals | 47966=144 (0), 48575=144 (0) | 00-90, then 91, 92, 94 (BCD) |
| Clock stopped (new) | 41514=182 (53): `DEC (HL)` on the clock's tick counter -> `OR (HL)` | clock 00 throughout, goals and play as without (33 minutes on the clock without) |
- The archive's "Goals scored by Player 1" (46550=90) poked the score byte itself: BCD, so 90 showed as 61 after a
  goal, and the match-start reset (0xBB5C `LD HL,0` / `LD (0xB5D6),HL`; 0xBDBD the other start path) zeroes it, so as a
  start-state trainer it did nothing. Fixed: BCD 90 (144) into both resets' `LD HL,0`. "Goals scored by Player 2" had
  value and guard swapped (it cleared team 2's goals once); fixed the same way for team 2. Team 1 is the team that
  starts at the left-hand end: Player 1 in a 1-player game, the computer's side is team 2.
- Clock stopped is not in the archive: with it a match has no half time or full time; leave it through the pause
  menu (H, QUIT MATCH).
- Not offered: "team 2's goals do not count" (0xB5F9 `JR` -> `RET`): the registers it leaves differ on the way into
  0xA492, not checked.

## NXC and test copy
- `python -m nexclash.match_day_2 nxc REFERENCE_DIR BUILD_DIR OUT.nxc [FIELDS.json]`: base = the stamped
  _sprites.nex, the .tap with --start match_day_2.z80 (34,857 bytes from the tape, 183 carried in 9 sites);
  build_screen = 194 (the SCREEN$ data in the .tap); the 3 cheats from match_day_2_nxc.pok as trainers; ZXDB 3070.
  Checked on writing: the .nxc rebuilds the base byte for byte, each trainer changes exactly its POKEs' bytes.
- 1.0 test copy: .nxc 33,877 bytes, MD5 49ba4c6769c753c662b2f27538893ad3 (nxc_fields.json: PRF1 and INF1 fields,
  patch by Jon Attree, ZXDB 3070), the .tap, the .nfo (the nxc repo's make_nfo.py), README.txt, captures (OverSpec
  from the menu; original / build pairs from the recordings).
- 1.0 published as tested. 1.1 test copy: "/home/jon/nxc-test/Match Day II 1.1 test", .nxc 34,320 bytes, MD5
  8cbc0d0a254a0539b89692f2b462d0d4 (`VERSION`; nxc_fields_1.1.json: 1.0's with changes, notes, tested, replay, pace
  and nexclash updated), cheats and loading picture as 1.0, .nfo, README.txt, OverSpec captures from the menu.
- OverSpec attract preview: ~/.local/share/overspec/previews/3070.rzx (+ .reel, .json with the recorder credit):
  match_day_2_boot.rzx from frame 600 for 3,000 frames (a 1-player match on the green pitch, no cheats); replays in
  step with the toolkit (3,600 frames); not yet run through OverSpec's preview worker.

## Hardware checklist
Open the .nxc with the Ocean .tap beside it on a Next (1MB). Check: the loading picture while patching; the
joystick menu, the main menu; a 1-player match: players in their team colours over the pitch lines with no clash
(team 2's cells no longer turn the lines yellow), players solid (no line through a body or head; the pitch between
the legs), the ball white with
its shadow, the kickometer marker over the controlled player, keepers facing the right way at both goals and while
diving; players near the top and bottom edges and at both sides while the pitch scrolls; nearer players in front;
a goal (the blackout, no sprites left), half time and full time (no sprites left), the pause menu (H) and back;
COLOUR SCHEME: each scheme in a match (the white pitch: black team 1 and ball, red team 2); a twin-player match (the
double kickometer marker for player 2); the cup and league tables; while the pitch scrolls, whether the figures and
the lines move together (flicker: sprites a frame ahead on 18 of 300 frames); speed and sound as the original; F8
speeds kept.

## Open
- Hardware: not tried.
- 1.1: the owner's play (solid players).
- The twin-player recording stalled at the kick-off after the computer's goal (the original too: the game or the
  scripted input, not the build); it ends with QUIT MATCH. Half time and full time are in matchdy2.rzx.
- No high-score table exists; the name entry is TEAM NAMES (in match_day_2_cup_league.rzx).

## Lessons
- [local: the trash page] A pass whose screen writes are display-only can run unchanged with its MMU slot on a page
  nobody shows: every register and game byte the original's, the sprites from the game's own object data (observed:
  4 recordings, every pass).
- [local: graphics change under a key] The keepers' graphics are mirrored in place, so the verifier's truth cache must
  key on the graphic bytes, not only the address; keyed on the address it passed stale truths (demonstrated: the
  unit cases failed 56 of 56 facings until fixed).
- [local: a stable start for the .nxc] A game that builds its graphics after a menu cannot take a later start state
  from its tape (10,277 bytes would be carried); build from the tape-loaded state and take the atlas from a later
  snapshot as a second input (observed: 183 bytes carried).
- [card patch.pace-limiter §Use / do not use] A pass that keeps running unchanged can still use a game-routine window:
  run it at 28 MHz, scale its time by K, nest the hook's own work: here K = 99 (JNext 1.3.5; Match Day II's pass) gave
  -0.25% / +0.16% where the unscaled pass with the hook was +1.56%.
- [local: the kickometer is wall-clock] Lockstep in the pace meter breaks at a kick taken a frame apart (seed 2,
  update 202): the kickometer runs on interrupts. Measure pace up to that point.
- [local: the human kicks off] A scripted random input can stall a match at the kick-off (twin player); the pace
  profile needs fire presses after the first-half menu, or no update runs and the meter says "keys did not reach
  play".
- [local: solid means the silhouette] An enclosed fill left half of each player see-through (open outlines); the
  row-and-column span fixes it. Draw every frame over a line grid before the owner plays.
- [local: OverSpec pace] OverSpec scenario keys are timed by frames, so two builds play different matches; pace
  stays with the lockstep meter (JNext) until OverSpec keys input to updates (observed: 1.0 and 1.1 a frame apart).

## Technique use
- detect.pacing-structure: helped (the 25 Hz main loop, the handler's draw and sound with catch-up)
- detect.gameplay-screen-readers: helped (no reader: the pass's writes can go elsewhere)
- patch.xor-shadow: used (the trash page is the shadow; sprites from the records, not from it)
- patch.pace-limiter: used (game-routine window, K = 99, the commit nested)
- patch.whole-altrom-image: used (Sinclair's ROM, hooks at 0x3A08, the IM 2 vector bytes kept)
- patch.restore-speed: used (every hook; the every-site matrix at four speeds)
- patch.preserve-r: used (every hook; R compared at every event, a one-off negative caught)
- verify.update-locked-pace: used (JNext pace, lockstep to 600 updates)

## Friction
- reuse: [tool nexclash.hooklib] hide_cases, every_site and hlib_pace (game-routine window, nest) reused; matchday.enclosed_mask for 1.0's fill (1.1: the negative control)
- retries: [local: the truth cache keyed on the address passed stale keeper images; the double marker image was one row high; the first pace profile never kicked off]
- environment: [local: JNext 1.3.5 headless with the card cspect-next-1gb-fixed.img; tap2sna for the loader state]
- hand-rolled: [local: scripted recordings with the shared Machine (menus, cup, league, twin player); cheat free runs]
- scratch: [none: scratch scripts stay in the session scratch, none added to the repo]

## Stage log
- 2026-11-30: stages 1-3 (analysis, engine, verifier, three recordings, cheats, pace limiter, record, .nxc, test copy),
  about 7 h, about 330 tool calls, 0 owner rounds.
- 2026-11-30: 1.0 published; owner round 1 (see-through players) -> 1.1: the fill rule, its model, two negatives,
  re-stamped, pace, test copy; about 1.5 h, about 70 tool calls, 1 owner round.
