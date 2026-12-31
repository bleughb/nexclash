# wwf_wrestlemania (128K, Ocean, 1991): one-on-one wrestling, five opponents loaded one at a time

Techniques: patch.clean-scenery (the part drawer is replaced: the ring is drawn without wrestlers), patch.display-atomic-switch (sprites change at the game's own flip)

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. 
Inputs: the tape (turbo release) and the state it leaves when it has loaded; five recordings of a person's play, one a match, cut from one game.
Engine: nexclash/wwf_wrestlemania.py; hooks asm/wwf_wrestlemania_hooks.asm; checks nexclash/wwf_wrestlemania_check.py.

## The game
- Two programs that load each other: the front end (from 0xA098) and the match program (from 0x81E2). A new game loads the match program again (0xBA22), a
  lost game goes back to the front end (0xD20D, then 0xBA4F). Each opponent is loaded before his match; W51 is the ending, not an opponent.
- Two wrestlers, records 0x8BFE (player) and 0x8C5C (opponent). A wrestler is up to six parts of 24 x 21 dots: a table of (dy, dx, picture) lists.
- Pictures: 126 bytes, three bytes ink and three bytes mask a line, at 0xC000 of bank 3 and 1 (player, the two facings) and 4 and 6 (opponent). Numbers 0 to
  91 are shared by all; 110 to 119 are other pictures in every match.
- Two screens, banks 5 and 7. A pass is three frames; the flip at 0x8301 waits for the interrupt. Interrupts are off in play (IM 2).
- A set dot is white, a cleared one black: a wrestler is white with his drawing in black and a black ring of his own mask.

## Patch plan (STANDARD 4-5)
- Routine 0x8AAF: figure plotter. Evidence: 0x8B53 LD (HL),A
- Routine 0x901F: other. Draws the front ropes and the near posts.
- Routine 0xAFC2: character printer. Evidence: 0xB037 LD (DE),A
- Routine 0x91E1: other. Evidence: 0x91FC LDI
- Routine 0x99E7: attribute writer. Evidence: 0x9A03 LD (DE),A
- Chosen: patch.clean-scenery (the part drawer draws nothing, the game restores a bare ring), patch.display-atomic-switch (two screens, sprites change at the game's flip). Rejected: patch.ula-half-pixel-scroll (the ring stands still).
- Render model: each pass restores the ring in the hidden screen, draws the parts by depth with the ropes between or in front, then clock, boxes and panel, and flips.
- Figure plotters: 0x8AAF-0x8BFD
- Drawn over figures: 0x901F-0x9154: front ropes and near posts, cut out of the sprites below them
- Drawn over figures: 0x91E1-0x92CE: portraits and bars at the bottom, cut out of the sprites
- Drawn over figures: 0xAFC2-0xB03B: digits of the clock and the pin count, cut out dot by dot
- Drawn over figures: 0x9C88-0x9D26: the two bars of a hold, cut out of the sprites
- Design: the part drawer is replaced by a note; everything the game draws later over a wrestler is noted too. At the flip each part's picture goes into
  sprite patterns, cut by the notes behind it, and the finished half is shown when the interrupt comes. The ring's screen memory holds no wrestler.
- Design check edges: no figure on cells with ink = paper in the first match except under the end wipe; x 248-255 and both sides are clipped by the game by whole byte columns, and the sprites are compared there dot by dot (Verify).
- Design check list: figures standing but not drawn in a pass are expected: each pass restores the ring in the hidden screen and draws every part again, and the build's sprite list is that pass's parts (compared at every flip).
- Design check slowdown: a pass is three interrupts in the original and in the build, busy or not (see Verify).
- Design asks: effects, outlines, colour differs, items
- Clean scenery: possible: the ring stands still and the game restores it itself, so the build's screen holds it without wrestlers; no option is built.
- Smooth redesign: not: the ring stands still, and the wrestlers move at the game's own pass rate.
- See-through effect: no: every part has a mask (0x8B50 AND D), nothing is mixed with the ring.
- Player figure: not told: the player's record is 0x8BFE; the keys move it in every match of the recording.
- Figure outline: mask: the game's own ring, one dot up, down, left, right, black; option `No figure outlines`.
- Masks: the game's own; gaps between arms and legs stay open as in the original.
- Player colour: chosen ink 6, bright 0: owner, 2026-12-29, "RE wwf, tan and pale blue are good enough - we determined in other games that these variations of colours can add a lot to games"; tan is Next (6,4,3 of 7), ink 6 only the nearest Spectrum name. The original draws every wrestler alike, white (0x47) with black lines: none has a colour of his own.
- Colours kept: #DB926D, #6D4924, #92B6DB, #494992: owner 2026-12-29, "RE wwf, tan and pale blue are good enough - we determined in other games that these variations of colours can add a lot to games"
- Figure colours: by type: both sides use the same pictures (91 are shared by all), the player is always tan with a brown shade, the opponent always pale blue with a dark blue shade; the black drawn inside a wrestler takes the shade, so trunks and
  boots that are black in the original are dark blue. One colour a wrestler, taken from the bank he is drawn from, never from the screen.
- One picture with two bodies: a rare hold is drawn by the game as one picture of the player's set. Both bodies are tan there (14 passes in match 3).
- Depth: draw order; ropes in front of or behind a wrestler as the game decides (depth 0x74).
- Wipe: at the end of a match the ring goes black cell by cell (0x99E7, table 0x9D27); the sprites are cut by the same table.
- Default 1: met: every part of both wrestlers is in a sprite, cut and ordered as the original
- Default 2: met: the screen is the game's own ring without wrestlers; no colour cell differs
- Default 3: met: draw order kept; ropes, posts, clock, count, boxes, bars and portraits cover them as in the original
- Default 4: met: one fixed colour a wrestler
- Default 5: met: a wrestler is on show as long as the game draws him
- Blitter evaluation: not used: a part is cut by up to a dozen rectangles and masks a pass; the CPU's work fits: without waits 84,000 to 165,000 of 212,724 T a pass.
- New feature: Opponents load from memory, no tape prompts
- New feature: The wrestlers in colours of their own
- New feature: NXC option: no figure outlines
- Colours go by role, not by wrestler: the same wrestler's pictures can stand on either side; the outline is black.
- Colours chosen: tan 6,4,3; brown 3,2,1; pale blue 4,5,6; dark blue 2,2,4; black (nine-bit, 0 to 7 each). The look sheet of five opponents was looked at.
- Outline option: `No figure outlines` (NXC), off by default: the default keeps the game's own black ring.
- Later parts: served: the tape's 50 blocks lie in the build's own pages and answer the loader's block routine 0xBBA0; checked through all five matches, the ending, a lost game and the next one, with each of the three wrestlers
- Load and save blocks: load: the tape's 50 blocks lie inside the .nex and answer the loader's block routine 0xBBA0 (front end, match program, each opponent, ending); the player needs the .nex alone, no tape and no other file. Save: none is hooked; none was met in the five matches.
- Joystick: none: the game reads Kempston itself (0x8165 IN A,(0x1F), when 0x81B7 is 0: its own control choice).
- Open calls: none: the part drawer is hooked at its entry 0x8AAF, so every caller reaches the hook; no A0 machine run was made for this game.
- Pace loop: 0x8301: not measured by looppace (interrupts are off in play and the hook counts interrupt lines at the flip); the engine's own run, by thirds of each recording with the first pass left out, build against original: match1 1.0006, 1.0000, 1.0000; match2 1.0003, 1.0003, 1.0000; match3 1.0005, 1.0000, 1.0005; match4 1.0002, 1.0000, 1.0000; match5 1.0004, 1.0000, 1.0000.
- Pace start: 800-810:ENTER; 1100-1110:1; 2000-2010:SPACE; 2500-2510:SPACE; 3000-3010:ENTER
- Pace keys: O
- Keys of the comparison: only O: the build starts about 65 frames later (it makes its pictures first); pressed by frame, the other keys meet the fight at another moment and it goes another way.
- Pace pass: 0x8301
- Pace original: plain: the .z80 has no tape and waits at the loader's block routine 0xBBA0, 0xBC25, for the match program
- Registers left out of the comparison, with the instruction that overwrites each before it is read. Behind the part drawer: A and F by 0x8A98 and 0x8A9B
  (next part) or 0x81BC and 0x81BF (end); B and C by 0x81BA and 0x81C0; H and L by 0x8AB3 and 0x8AB6, 0x9023 or 0x830D; D and E by 0x8AB8, 0x9026 or 0x91EB;
  A' and F' by 0x8AF9 with 0x8AFB. Behind a digit: F by 0xAFC7. Behind a wipe step: F by 0x9A02.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-30, pace 0.9975 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); h not judged: the gaps of 6 of 21 figure(s), never told from the scenery in the sprite's place and pose (first frame 3311 (build frame 3377) at (100, 90)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build and pictures
- The tape's blocks lie in Next pages; the loader's block routine (0xBBA0) is answered from them. The hooks go in again after every load of the match program.
- The pictures of a match (four banks) are made by the hooks when the opponent has loaded: 62 frames of black screen (about 1.25 s), once a match.
- For a later version, not tried: make the pictures when the opponent's last block has come from memory (the loader hook h_load) instead of at 0x8FB8, if the screen
  then still shows the loader's picture or text (not checked); the build changes, so it needs its own checks.
- Not shown any more: press play, stop the tape, rewind.
- Palette: a wrestler's sixteen entries are body, inside, outline; 12 are free for painting. Painting: a colour map over the pictures' bytes, 64K of it.
- The 128K's own ROM 1 stands in the alternate ROM; the hooks lie in its keypad code, the start-up tail in its zeros at 0x3C98.

## For the look
- Look moment 1: frame 3311: one wrestler alone in front of the big emblem, solid pale blue with dark blue hair, arm and boots, the same pose and place as the original's white one; ring, ropes, clock 4:50 the same.
- Look moment 2: frame 3611: the two locked together at the front, tan left and pale blue right, each whole; in the original they take white, yellow and green from the cells. Between the blue one's legs the board shows, as in the original.
- Look moment 3: frame 3911: the tan one stands and holds the pale blue one on his knee; which arm is in front is clear; the joystick pictures and energy bars the same.
- Look moment 4: frame 4211: the tan one lies on the mat in front of the feet of the pale blue one; the mat, the board and the picture of the hand at the left the same.
- Front scenery: the wrestler lying on the mat, frame 3569 near x 176 y 176: his own bare thigh, set dots in the original too; the mat behind it is plain as well, so the two look alike. Nothing hides him there.
- look_pictures (engine): the parts of the three wrestlers and five opponents, read from the tape beside the start state (or in the reference folder), name the
  game's own shape and black inside, so that they are not taken for filled gaps.

## Verify
- Original and build play each match side by side, each on its own: registers and memory at every patched place, every dot and colour cell at every flip and
  every step of the wipe, and the sprites against a model made from the original's own part calls.
- Unit cases: every picture of all four banks at places over every edge, under every covering, and in the wipe. Planted faults: 23, one for every hook and for
  the drawing steps. Delivery: from the tape through all five matches, the ending, a lost game and the next one, with each of the three wrestlers.
- Places no recording holds: the wrestlers set under ropes, posts, clock, bars, boxes and portraits.
- Sprites: at most 35 at once (128 allowed), at most 16 on a line.
- Pace is counted in interrupts: three a pass in both. The flip counts the interrupt lines gone by and waits for the third (no fixed waits: the work differs by
  more than a frame from pass to pass). JNext: 1,030 of 1,030 passes three frames, speed 0.999 of the plain build.
  The simulated T of the original must not be used: it lacks the 128K's contention and gives 0.96.

## Emulators
- JNext: from the start through menu, talk, match: original beside ours, holds and boxes included.
- OverSpec: both builds start, take the keys and play a match.
- JNext, pictures 4 or 5 frames apart, original above build: the start of match 1, a clinch, a lift and throw, and a lost game with the next load: no wrestler
  twice or missing; the build runs about 1.25 s behind from the start of a match (the pictures).
- JNext, the build made from the start state, plain and sprites side by side: match 1 won, the next opponent loaded, match 2 played; match 2 won, the
  third loaded, match 3 begun; 24 pictures 4 frames apart of match 2 and of match 3, and a match 2 lost and played again. A test aid was used for the wins:
  at one moment 1 written to 0x5B09, then the keys 1 and ENTER held; the game then goes on at 0xD06A (its own shortcut, 0xC182). Each load: the name
  loader at 0xBB1E goes to 0xBB39 and reads through 0xBBA0, which the build answers. Not seen in an emulator: opponents 4 and 5, the ending.
- The two programs: the recordings' match program has another name loader than the tape's (below, Lessons). The proof of the loads is the build from the
  start state; no recording holds a load.

## Not proven
- No board test. The two-player game was looked at in the simulator only for its first seconds. A step of the wipe can show a new letter one frame late in column 31.

## Lessons
- [local: at the look sheet; cost 1 repair; several pieces cut from recordings into one file name in one program] failed: all five rows of the sheet showed the
  first match, because the replay keeps a recording by its path. Cure: a file name of its own for every piece.
- [local: at the look sheet; cost 1 look; a picture taken at the flip] failed: the sheet drew the screen on show before the flip, not the one that was compared.
- [local: at the pace figure; cost not measured; a 128K game that waits for the interrupt] failed: the original's simulated T gave 0.96. Cure: count interrupts.
- [local: at the emulator's speed test; cost 1 repair; a fixed wait for each part that gives the drawer's time back] failed: heavy passes took a fourth frame,
  light ones only two; the mean pace (0.9987) hid it, the slowest stretch (0.945) showed it. Cure: count the interrupt lines and wait for the third at the flip.
- [kb lesson.negative-control-must-reach-path] worked: hooks the recording does not reach (ropes, boxes, clear) were only caught with the wrestlers set there.

- [local: at the emulator pictures; cost 3 runs; a .nex made from a mid-match state of a recording] failed: it reset to BASIC at the next opponent's load,
  plain and sprites alike. A fault of the test method, not of the build. Cause, traced by breakpoints: the recordings' match program loads a file by name
  with the ROM (0xBB1E, 0xBB5F CALL 0x0556), the tape's goes 0xBB1E JP 0xBB39 and reads through 0xBBA0, the routine the build answers. The path: 0xBA83 CALL
  0xBB1E, 0xBB5F, the ROM's 0x0556, 0x053F with the fire key (SPACE) still held, 0x0552 RST 8 (BREAK), BASIC. Cure: make emulator builds from the start
  state only, and win a match with the game's own shortcut (a memory write, 0x5B09).

## Technique use
- patch.clean-scenery: used
- patch.display-atomic-switch: used

## Stage log
- 2026-12-30 engine, checks, delivery from the tape, sheet of five opponents looked at; both emulators looked at.
- 2026-12-30 main merged, builds unchanged; pictures named for the look check; notes lines for the stages; emulator pictures close together.
- 2026-12-30 the loads after a won match seen in the emulator (opponents 2 and 3); the reset of the mid-match test build traced to the recordings' loader.
- 2026-12-31 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.

## Friction
- reuse: [local: the model of the parts serves dots, order, colour and ownership checks] nothing to add
- retries: [local: at the look sheet; cost 2 repairs; one file name for several pieces, and the wrong one of two screens drawn] the sheet's faults, not the build's
- environment: [none: nothing of the machine stood in the way]
- hand-rolled: [none: unit cases and planted faults are in the engine's check module]
- scratch: [none: no script is needed again]

## Lesson use
- lesson.negative-control-must-reach-path: used
