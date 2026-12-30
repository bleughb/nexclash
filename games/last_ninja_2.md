# last_ninja_2 (128K, System 3, 1988): flip-screen fighting game in six levels

Techniques: patch.clean-scenery (the plotters leave the buffer clean), patch.display-atomic-switch (sprites change outside the beam's window)

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Looked at in JNext and OverSpec.
Inputs: the level 1 snapshot (made from the tape most files share), the six level recordings (one a level), the tape with all six level blocks.
Engine: nexclash/last_ninja_2.py; hooks asm/last_ninja_2_hooks.asm; checks nexclash/last_ninja_2_check.py.

## The game
- Six levels, six programs with one engine at other addresses. A level is 37,778 tape bytes at 0x5E00, started at 0x5E40. Level 1 is loaded before the
  game starts; a finished level copies a loader high and reads the next block from tape.
- The window is 192 x 136 dots, one colour (black ink on dark white). No scrolling: the game flips screens. Interrupts are never on.
- Figures are put together from parts: an ink part (plotter 0x9806) or a masked part (0x98E5) into a buffer at 0xEA20, 28 bytes a line. Scenery pieces
  (0x952C) drawn after a figure cut it. The copy 0x9333 takes the buffer to the screen. The main loop is 0x66CA (level 1).
- The game reads R (0x78B5) to pick an enemy's move: every hook gives R back.
- The 48K ROM is read by the game (font, and lists whose pointer is 0): the build brings both of the 128K's ROMs.
- A tape of most files loads its later levels with its own fast loader and waits for a key first; the tape the levels are taken from reads them through the
  ROM's routine. The two differ in the loader alone: two bytes of its head and 105 bytes of its source. The build takes the tapes' bytes there.

## Patch plan (STANDARD 4-5)
- Routine 0x9806: figure plotter. Evidence: 0x9819 LD (BC),A
- Routine 0x98E5: figure plotter. Evidence: 0x9902 LD (BC),A
- Routine 0x952C: other. Draws the scenery pieces that lie in front of the figures.
- Routine 0x9333: screen copier. Evidence: 0x934B LD (HL),E
- Routine 0x65EB: attribute writer. Evidence: 0x65F2 LD (HL),A
- Routine 0x86E9: erase. Evidence: 0x86F7 PUSH DE
- Chosen: patch.clean-scenery, patch.display-atomic-switch
- Render model: each pass restores the ground in the buffer, draws the figure parts, then the pieces in front of them, and copies the window to the screen.
- Figure plotters: none: 0x9806 and 0x98E5 draw them into the buffer 0xEA20 (the build leaves them out), which 0x9333 copies to the screen
- Drawn over figures: 0x952C-0x9805: front scenery pieces; the build takes their dots off the sprites
- Design: 36 bytes in the two plotters (OR becomes CP, one bit each, same time, same R) keep the figures out of the buffer; the screen gets the bare
  scenery; CALLs at the plotters, the pieces, the text, the list's begin and clear note what is drawn; at the copy the figures are put together, one for
  each record, cut, ringed and shown as sprites. Level changes: the ROM's tape routine is answered from the build's own pages.
- Design asks: outlines, colour none, items
- Clean scenery: possible: scenery pieces drawn into a buffer; done, the 36 changed bytes leave the buffer as the ground alone.
- Smooth redesign: not: the window does not scroll, and figures move at the game's own pass rate.
- See-through effect: no: every part goes through its own mask or OR; the dissolve at a death (0x7B53) is followed by the sprites.
- Figure outline: mask: 1 dot up, down, left, right round the whole figure (never round a single part), dark white; none on the swarm (loose dots).
- Masks: the game's own: a masked part's mask clears what lies under it; an ink part has no mask.
- Player colour: game ink 0, bright 0: the window is filled with attribute 0x38 (0x66A6 LD A,0x38, CALL 0x65EB) and the ninja is drawn in its ink; the ring makes him stand out on dark ground.
- Player figure: frame 4612, 65,74-78,111: the only standing figure on the screen of level 1's recording there (the other lies beside the square)
- Figure colours: by the record's kind, not by the picture (guards and the ninja share pictures): ninja, weapons, swarm, panther black; guard dark red; boss,
  juggler, bat dark magenta; boat, cart dark yellow; crocodile dark green; item (level 2's rider), helicopter dark blue; spray dark cyan. The original
  draws them all in black: the colours are chosen, and `SORTS` in the engine is the one place to change them.
- Depth: draw order; a later figure lies in front, and pieces drawn after a figure's first part cut it.
- Design check hooks: the two draws are the part plotters; speed is kept by the game's own wait, not by the hook's timing: pace thirds 0.987 to 1.001 in the whole verify (model), 0.996 of the plain build on JNext (level 1).
- Design check list: the four marked places of list.png (level 1, frames 545, 5332, 8299, 17563) show no figure the screen keeps without a draw: black or chequered ground, or a figure's own black body, still holds the older picture's dots. The verify compares every window dot with the original's screen at every copy over the six whole recordings; the one allowance is the dots left behind (see Verify).
- Default 1: met: every figure part of the six levels is in a sprite (1,258 pictures, 408 different), cut and ordered as the original
- Default 2: met: the screen is the game's own window without the figures; no colour cell differs from the original's
- Default 3: met: draw order and the pieces' cut are kept
- Default 4: met: one fixed colour a sort; the ninja black as in the original
- Default 5: met: a figure is on show as long as the game draws it, and gone at the next pass that does not
- Blitter evaluation: not used: the parts are merged as 4-bit dots with masks and cuts, which a block move cannot do; a changed figure's patterns go by the CPU
- Later parts: served: levels 2 to 6 stand in the build's own pages and answer the ROM's tape routine (0x0556) when a finished level asks for the next block; checked from level 1 to 6 (a swapped block fails), level 2 reached that way in an emulator
  (median 213 picture bytes a pass, 708 at most); the pass's wait takes the added time (median pass 120 to 190 T longer than the original's).
- New feature: Guards, bosses and creatures in their own colours
- Register changed on purpose: 0x9806 A, A', B, C, D, E, IFF: only A is meant (CP for OR in the plot loop: A keeps the ground byte, which the game writes back); the check's measure of this site runs on through the changed bytes and compares at another turn of the loop. Measured with each changed run on its own (deadcheck with GAP 0, 6,000 frames of level 1) 0x9806 changes nothing and no register the game goes on to read differs.
- Joystick: none: the game reads the port itself (0x82AF IN A,(31))
- Look moment 1: the first screen of level 1, the ninja standing at the top left: black on both sides, in the build whole with a dark white rim; drum, stand, railing, trees and panel are the game's own.
- Look moment 2: the same place five seconds on (timer 00:00:09): the ninja has not moved on either side; the screen is the same apart from the figure's rim.
- Look moment 3: timer 00:00:13, the same: ninja whole at the top left, no dots left elsewhere, scenery and panel unchanged.
- Look moment 4: timer 00:00:18, the same; the four moments show one figure standing still, so no overlap, turn or walk is judged here (the verify and the emulator looks cover those).
- Pace start: 90-130:0
- Pace keys: 6, 7, 8, 9, 0
- Pace pass: 0x66CA
- Pace: the hooks' time is taken from the game's own wait; what does not fit is owed to later passes (at most 512 lines). The wait and the copy are given
  back with the ULA's waits of the original: 5,165 T a turn (4,107 without), 62,080 T a copy (58,600 without). The check asks 0.96 to 1.02 of every third
  of every recording; it adds those waits to the original's time by running its two calls again with them.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-30, pace 0.9964 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; h not judged: no figure of the original could be told from its scenery at any moment (4 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Verify
- The original and the build play each recording side by side, each on its own: registers (R too) at every patched place, memory at every copy, every
  dot of the window with the sprites on it, and the ring, inside, order and colour against a model read from the original.
- Whole recordings (19,810, 12,781, 10,626, 13,894, 10,365 and 15,767 frames for levels 1 to 6), through the engine's `auto` on 2026-12-30: identical;
  7,361,952 colour cells of the window, none coloured unlike the original; 5,670 unit cases; 22 of 22 planted faults; pace by thirds 0.987 to 1.001 (model).
  The same day the six whole recordings passed and were stamped (`selftest.py --verify --stamp`).
- Quick run (2,000 frames a level): identical; no figure without its sprite; the sprites' dots equal the original's figure dots; unit cases for every
  picture both ways round at the window's edges; 22 of 22 planted faults caught; the delivery from the tape (level 1 to 6, a swapped block fails).
- Known allowance: where a figure stuck out of the ground the game had saved, the original leaves its dots in the buffer and saves them as ground.
  No figure is in the build's buffer, so those bytes differ; the check predicts each of them from the two buffers.

## Emulators
- JNext (headless): levels 2 to 6 from moments of their recordings, original beside ours: a guard each (dark red), level 2's rider (dark blue), level 3's bats
  (dark magenta), level 4's cart (dark yellow, cut by the scenery), level 5's helicopter (dark blue), level 6's boss (dark magenta); ninja black throughout.
  Level 1 ended from the start file's snapshot: level 2 loads from the build's pages and plays. Panther and crocodile were not looked at.
- OverSpec: level 1 plays with its keys.
- JNext speed test on level 1: 0.996 of the plain build's speed (worst third 0.995). JNext's pass of the original's loop: wait 87,970 T for 17 turns,
  copy 62,080 T, as the simulator with the ULA's waits.

## Not proven
- No board test. Moves no recording shows (water effects of level 1, keys Q and a few others) have not been drawn.
- Level changes 1 to 6 are proven in the simulator from a level sent to its end, not by playing a level through.
- Level 6's end asks for a seventh block: it is dead code (no jump reaches it).

## ROM bytes
- The game reads ROM 1 as picture data: 933 addresses in the six recordings, within 0x0000-0x0368 and 0x3D00-0x3ECF. It reads no byte of ROM 0.
- Image 1 differs from the 128K ROM 1 only at the tape entry (0x0556-0x0559), the hooks (from 0x3C5F) and the start-up's tail and registers; none is read
  as data. The check "ROM image" holds this, with a planted fault (the 48K bytes at 0x004B).

## Lessons
- [local: at the emulator's speed test; cost 1 repair pass; a build that waits in place of the game's own loops] failed: the wait and the copy were given back
  as the T-states a clock without the ULA's waits counts (4,107 a turn, 58,600 a copy). The original runs both in slow memory or into the screen: about
  5,200 and 62,600, and the emulator showed the build 7 to 8 percent fast while the check, without those waits on either side, read 1.00. Cure: the two
  times are data of the game, and the check runs the original's two calls again with the ULA's waits (planted fault: the old times).
- [local: at the delivery test; cost 1 repair after the engine was called finished; the start file's loader is the release's own] failed: the level change from the start file's snapshot never began; every recording started from the other
  release, so no whole verify could see it. Cure: a delivery test that starts from the file built from.
- [local: at the engine's design; cost not measured; a plot loop that only ORs] worked: turning OR (HL) into CP (HL) keeps time, R and registers and leaves the buffer clean, so
  no drawing routine has to be replaced.
- [kb lesson.mask-ink-composition] worked: a part's mask clears what lies under it and its ink sets; one composed sprite figure per record gives the ring
  round the figure and no lines across the body.
- [kb lesson.negative-control-must-reach-path] worked: each planted fault was run until its own path showed it; the ground's fault had to be put
  into the build's memory, as no hook writes there.
- [local: at the unit cases; cost 1 repair; pictures that lie inside other pictures of this game] failed: a figure clipped at the top is drawn from the middle of its picture; the look-up took the wrong one
  until the entry had to fit the planes and begin a line. Only the unit cases showed it, no recording.
- [local: at the ROM path check over the whole recordings; cost 1 repair pass; the game copies ROM bytes into its pictures] failed: the check took 0x004B and
  0x004C for bytes the build had changed; they are the 128K ROM 1's own (6E 38), held against the 48K ROM only because the hooks stand in the keypad code's
  tail. Cure: the record says so, and a check holds all of image 1 against the 128K ROM 1.

## Technique use
- patch.clean-scenery: used
- patch.display-atomic-switch: used

## Stage log
- 2026-12-29 design: parts, pieces and copy proven on level 1; levels 2 to 6 read by pattern.
- 2026-12-30 engine built; six levels verified in whole in the simulator; level 1 and the level changes looked at on JNext; level 1 on OverSpec.
- 2026-12-30 the engine's `auto` (verify, unit cases, planted faults, delivery from tape), notes, record; the loader of the start file's release served.
- 2026-12-30 the ROM bytes the game reads held against the 128K ROM 1; the two known differences written into the record.
- 2026-12-30 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.

## Friction
- reuse: [local: the model that reads parts from the original's registers was the base of the dot, order and colour checks] nothing to add
- retries: [local: at the verify and the delivery test; cost 2 repairs; level 6's lock scene and the start file's loader] both found by checks
- environment: [none: nothing of the machine or the tools' set-up stood in the way]
- hand-rolled: [none: the planted faults and unit cases are in the engine's check module]
- scratch: [none: no script is needed again]

## Lesson use
- lesson.mask-ink-composition: used
- lesson.negative-control-must-reach-path: used
