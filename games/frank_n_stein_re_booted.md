# Frank N Stein Re-booted (48K, single-screen platform game, Colin Stewart 2011)

Techniques: `patch.attribute-shadow`

## Next session
Stage: A1, B1 and B2 in one go, without a person's recording. Recording: machine-played (level 1, then game over and the title).
Start with: `python tools/runner.py -d FOLDER next`.

## Snapshot and start (0b)
48K (a .tzx tape, loaded by `init`). File to process: the .tzx tape, MD5 a8091543ffc1c3e02a5ff811c3c4dcce. PC 0xFCFC (in RAM); IM 2, DI,
I = 0xFB (vector 0xFBFF -> 0xFCFC); up to 36 bytes below the interrupted SP. The title screen waits: S starts; A keyboard,
B Kempston, C cursor, D Sinclair (tested: S, then Z left, X right, M jump/activate).
- Controls: Z left, X right, M jump

## Suitability and coverage (stage 0)
Moving figures: yes (the player, the snake, the spinning drum and the rolling pair move over the platforms; preview and frame
sheet). GATE: CHECK, 1 CALL site never reached. Colour clash: yes (22.8% of frames; figures take the cells they cross).
- Gameplay reached: yes, level 1 played with score 6, lives lost, game over, title again (rooms seen 1)
- Open call 51028 -> 48857 (0xC754 -> 0xBED9): none. the screen's clearer, 18432 pixel / 2304 attribute bytes; machine search: 627815 frames explored from 4 start(s); nearest code run: 15 bytes away at 51013 (0xC745); prompts answered: 0. Disposition: entry: the hooks are on the CALLs 0xBEE5 and 0xBF01 inside 0xBED9, in line from its entry (0xBF01 only for a colour other than 0), and take what 0xBED9 itself pushes; this caller passes its colour like any other: 0xC750 LD HL,0x0007 / 0xC753 PUSH HL / 0xC754 CALL 0xBED9
- Machine-played calls: 10 (recording: machine.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xE1FA draws the figures (called once, from 0xDF45, for every figure): it reads an object block at (HL) into a work
  area at 0xFEC0 (position, graphic, previous position) and draws with XOR; 2,956 calls, 25,117 pixel bytes.
- observed: 0xE17E writes single pixels (74% of pixel bytes: 125,525 calls of one byte from 0xE059 / 0xE06C, loop 0xE000);
  0xE0C4 writes attributes under it (0xE025 / 0xE02C); 0xBED9 is the whole-screen copy (level start); 0xF0D9 writes
  attributes only.
- observed: IM 2 handler at 0xFCFC (alternate set used, AF' used, up to 36 stack bytes, OUT 0xFE); the survey's pace fact is
  "cpu" (no frame wait found for the main loop).
- inferred: 0xE000 is the figure update loop that XORs a figure out and in pixel by pixel; the object block's table is what
  A1 should hook for sprite positions.
- unknown at A0, answered in the patch plan: the object table's address and figure types; levels 2 and up; which object is which at 0xDF45.

## Patch plan (STANDARD 4-5)
- Routine 0xE000: figure plotter. Evidence: 0xE1C0 LD (HL),A
- Routine 0xE0C4: attribute writer. Evidence: 0xE133 LD (HL),D
- Routine 0xE1FA: character printer. Evidence: 0xE297 LD (HL),D
- Routine 0xDF72: rectangle filler. Evidence: 0xDF93 LD (HL),C
- Routine 0xF282: rectangle filler. Evidence: 0xF289 LD (HL),E
- Routine 0xAEF0: other. Evidence: 0xAF79 LD A,(HL)
- Routine notes: 0xBED9 clears the screen: it calls the filler 0xF282 for the pixels and for the colours. 0xE1FA prints the scenery's 8 x 8 pieces and texts, not the figures (corrects the A0 lead); the figures are the mover 0xE000, one CALL (0xDEF1). 0xAEF0 reads the colours round the player: floor, wall, spring, object.
- Records: 31 bytes, 0-7 at 0xFC02, 8-14 at 0xFD20; +0 x, +1 y, +2 picture, +4 height, +5 bytes wide, +6 type (bit 0: shifted at draw time, bit 1: overwrites, scenery), +7 colour height, +8 colour (0: none, the cells' own), +9 the old place. Record 0 is the player.
- Pictures (column by column): player 0x72C4, 20 of 16 x 16; 23 creatures 0x7544 + 160 n, 2 directions of 4, 8 lines high; barrel 0x83A4, 4 of 8 x 8; smoke of a death: 5 texts at 0x5E91, four pieces each (0x8B84). 213 pictures, looked at on one sheet with kind, address and every colour the 66 level tables give them.
- Levels 1-66 (0x8E27): odd = platforms, seven parts, then the lever; even = barrels, lever at the top right.
- Chosen: patch.attribute-shadow (render.paints_figure_attributes true: 0xE0FE LD DE,0x5800; screen.gameplay_reads_figure_attributes true: 0xAF63 LD DE,0x5800; mem.hook_page_slot_free true: slot 1, the ROM's only use is the BEEPER at 0x03B5 in slot 0)
- Rejected: patch.xor-overlay-keep-ula (nothing reads the figures' pixels: the picture need not stay under the sprites)
- Hooks (as built): the mover runs on, its two screen stores (0xE1C0, 0xE1C8) are CP (HL), the same time; its colour boxes and the floor tests use a shadow of the 768 colours in the hooks' page. 0xDEF1 notes the figure, the frame interrupt (0xFCFC) puts its sprites on show. The pieces' and rectangles' colours (0xE297, 0xDF93) go to the screen and to the shadow. 0xBEE5 / 0xBF01: the screen cleared, all figures off. 0xB31F / 0xB381: the smoke on and off. 0xBCB0: figures under a message box go back to the screen in the original's pixels and colours, the box is drawn over them as before. 0xE838: a sound holds interrupts off for up to 28 frames: the figures are put on show before it. 0xB3E0: no life left, see below. 0xE025: the end of the fast part.
- Pace: the mover's first part (it copies the record and paints the old colour box, all in RAM) runs at 28 MHz; that pays for the hooks.
- Default 1: met: the player, every creature, the barrels, the smoke. Not: the monster in the tank and beside the machine (records of type 2 on the stack, 32 x 16 pieces that build a picture up): scenery.
- Default 2: met: scenery, objects, signs, clock and texts stay on the ULA with their own colours at all times.
- Default 3: met: fixed order: barrels and creatures by record, the player, the smoke in front (the original XORs all of them).
- Default 4: met: one colour a figure, from the figure's own record, never from the screen.
- Default 5: not covered: figures stay exactly as long as the original shows them
- Player colour: dark white
- Figure colours: game: the creatures' colour is byte 8 of their record, fixed for the level; barrels bright white (0x47); the player's is 0, he takes the cells' ink, white on empty cells: dark white; smoke the same.
- Player figure: frame 922, 34,16-41,31: the white figure the keys move (it walks and climbs the platforms between sheet frames)
- Figure outline: shape: no mask exists (XOR); 1 pixel, up / down / left / right only, black: it does nothing on empty cells and parts a figure from springs, objects and platforms it stands before; that is all it is needed for here, so no light line. The menu line `No figure outlines` gives the build without it.
- Paint: palette entries 1 the drawing, 2 what it shuts in, 3 the outline, 4-15 free: 12 free entries in each of the 9 rows in use (rows 9-15 are not used at all). No hook writes a palette entry in play: the level's colour of a creature chooses its row. A colour map gives any pixel an entry 4-15 (`OUTLINE` a colour or none, `PALETTE` new values for 4-15), without assembling: only pattern and palette bytes change. Tried once: the player in three colours with a violet outline, then with none: game and hook code unchanged, the checks pass, the way back gives the default build byte for byte.
- Paint: outline, body and inside are data (roles, paint_figures); the sets of the variant without outlines are their own kinds ("player unlined"), painted by "*" and by that name, never given an outline.
- Margin: each picture has 1 pixel round it: creatures 2 sprites, player and smoke 4; at most 36 of 128 sprites and 72 of 128 pattern places, none saved by leaving it out (a creature is 24 wide).
- See-through effect: yes: the figures are XORed (0xE1BF XOR E); the default build is solid, the original's look is the NXC option `Original see-through`, off
- NXC options: `No figure outlines`, `Original see-through`: a byte each in the hooks' page, chosen among four sets of pictures; same places, same time.
- Clean scenery: possible: one still screen a level, and the ULA holds the scenery alone: no figure's pixels or colours reach it (but those under a message box)
- Holes: a non-ink pixel shut in by ink is black body; one joined to the outside is transparent.
- Figure mask: none
- Attribute squares: none: the figures' colour boxes go to the shadow only.
- Look moment 1: same room; player, snake, drum and pair solid, colours clear, nothing left behind; the build's picture is a few steps later (clock 2:54 against 2:55), the player just past the platform's end.
- Look moment 2: same room, every figure in the same place; solid, colours clear, nothing left behind; no two figures overlap.
- Look moment 3: same room; the player beside the cyan snake, both solid and told apart by colour, nothing left behind; drum and pair in place.
- Look moment 4: same room; player, snake, drum and pair solid, colours clear, nothing left behind; poses differ by the moment, not by the figure.
- Colour table, player (worst place: before the snake of level 1, where the original turns him cyan): dark white on black beside red platforms, violet springs and a cyan rope: readable in the pictures looked at (levels 1, 2 and 35).
- Leaving on the left: x 248-255 means -8 to -1: the sprite is half out of the picture on the left. Pixels the original leaves in column 31 then are not shown.
- Way a figure ends: (1) its next move; (2) a record with height 0; (3) the screen cleared; (4) a message box; (5) the player when no life is left: the game paints his start cells black (0xB3E3 returns from 0xDF72), then moves him there, unseen: his sprites go with that move.
- Event death: smoke at 0xB31F / 0xB381 over him, five pictures; then he is put at the level's start.
- Event level end: box, S; after level 66 the end picture with the tumbling player; C goes on, Q ends.
- Event game over: box, S, title.
- Reads its own picture: colours only (0xAF79, 0xAFDB, 0xB04F, 0xB05F, 0xB06F, one address helper); no pixels.
- Free memory: over ten runs from the title (every key, both level ends, deaths, level 66, levels 4 and 35 at random) the system variables from 0x5C80 are not read, written or run: the start-up tail. The ROM: the BEEPER (0x03B5-0x03F6) runs; the sounds read 0x0000-0x00FF as noise and as delays (nine places: 0xE8AB, 0xE8D7, 0xE8EE, 0xE9F9, 0xEA41, 0xEA52, 0xEA74, 0xEABA, 0xEA9A). A Next's ROM has other bytes there: those nine read a copy in the hooks' page.
- Two values the design rests on, by the code and by a run: the box's place (rows 8-12, first column 26 less the text's length, halved: the same in all three boxes) and the longest time with interrupts off (28 frames: the sounds).
- Seen by itself (machine player): level 1, two deaths, game over, title, second start.
- Seen by force: all 33 odd levels from their first pass and levels 2, 4 and 66; both level ends; the last death; the end picture and C.
- NEVER SEEN, because no person's recording exists: a level played to its end; seven parts collected in play; levels 3 to 66 longer than a few seconds; the even levels 6 to 64 other than their tables (same code and creatures as levels 2, 4 and 66); a new high score; the clock running out; the Kempston, cursor and Sinclair choices in play.
- replay proof: the whole machine recording of level 1 to the title (6,000 frames) and forced scenes only; no human recording exists.
- Pace start: 5-20:S
- Pace keys: Z,X
- Pace pass: 0x8E72
- Blitter evaluation: not used because the only block moved is a picture's patterns, 256 or 512 bytes when a figure changes its picture; CPU output at 28 MHz (docs/DDMA.md).
- Unconvertible: the lamps, springs, objects and the lever keep their cells' colours as in the original.
- Design asks: effects, see-through, unconvertible
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-26, pace 0.9961 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-26, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 450, (204, 95): look there); g not judged: items the notes keep on the ULA ("scenery, objects, signs, clock and texts stay on the ULA with their own colours at all times"), where they have the game's attribute squares: convert them, or `- Attribute squares: kept: <reason and evidence>`; h not judged: the gaps of 1 of 5 figure(s), never told from the scenery in the sprite's place and pose (first frame 321 (build frame 337) at (69, 121)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-26, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Verify: at every hook the original and the build run from the same state and must end the same: registers, all memory (dead stack apart), the shadow = the colours the original has on its screen. The two screens may differ only by the pictures of the game's own records and by cells the mover painted. At every interrupt, sound and clearing the sprites on show must be those records' pictures, places and colours; none changes while the picture is drawn; none is shown that the original hides in black.
- The same by force (`FORCED` in the engine): levels 1-65 odd and 4, both level ends, a death, the last death, level 66 and the end picture; every picture at every place in its cell, at four processor speeds.

## Verify (B2)
- Whole machine recording: 6,000 frames, 2,717 moves of figures, 14,120 screens and 4,236 sprite sets compared: no difference. At most 5 figures and 9 sprites; by force 10 figures and 15 sprites.
- By force: every picture (also half out of the screen on the left) at four speeds, 33 odd levels, both level ends, two deaths, barrels, the end picture: no difference. Planted faults: 12 of 12 caught.
- Noise sounds: 16 of them, on a ROM of other bytes: every output at the same time as with the 48K ROM's bytes.
- ROM: the death sound calls the 48K ROM's BEEPER; the Next's own ROM goes on from there into a second ROM, which the simulator holds empty. Every build brings Sinclair's ROM (`plain_rom: sinclair`; the sprite builds the same way, their hooks' page stays in slot 1).
- Visible colour cells: the mover changed 994 on the original's screen in the recording, none in the build.
- Speed in an emulator beside the original: the whole run of the final build 0.996 (B2's pace step: busy third 1.0065, quiet third 0.989); 500 passes a level: level 1 0.73 % faster, level 2 (barrels) 0.47 % faster, level 35 0.40 % slower, level 45 0.29 % faster.
- Looked at beside the original: levels 1, 2 and 35, both level ends, a death, the last death, the box, the title after it, level 66 and the end picture.
- Final builds (with Sinclair's ROM), JNext beside the plain build: level 1 through a death and on, the same pictures. OverSpec: plays, through a death and the restart, as the plain build.

## Open
- The lessons tagged deferred below hold for other games too: they go into shared cards with the next card batch.

## Lessons
- [none: the first survey reached play with the keys read from the title screen] failed: none this stage
- [local: the title screen of this game prints its controls] worked: the start key and controls given from that screen reached play at once.
- [deferred Open: reconsider when the next shared-card batch opens] failed: a hook in the frame interrupt made the displaced CALL itself; the called routine finds its list behind its own return address, and the title froze. Before a displaced CALL is made from a hook, read what the routine does with its return address; give it the original one and jump.
- [deferred Open: reconsider when the next shared-card batch opens] failed: every comparison was clean while the player stood under GAME OVER: the original paints his cells black there to hide him. Check over every forced event that no figure is on show whose ink cells are ink = paper in the original.
- [deferred Open: reconsider when the next shared-card batch opens] worked: no recording: levels set by number, the player put next to the lever or a creature at the first pass, and the machine player gave all scenes in 6 to 15 seconds each.
- [deferred Open: reconsider when the next shared-card batch opens] worked: the plotter's own first part (record copies and a colour box, now in RAM) at 28 MHz pays for the hooks: levels with ten figures went from 4 % slower to 1 % faster, with no wait loop.
- [kb lesson.right-edge-wrap-vs-sprite-clip] failed: a figure that leaves on the left has x 248 to 255; the game draws its second column at column 0, the sprite stood at the right edge. The forced scenes never went there, the machine recording did. Test every picture at both edges, x wrapped, against the original's pixels.
- [deferred Open: reconsider when the next shared-card batch opens] failed: the ten free runs counted ROM reads but the note only named the BEEPER: sounds read the ROM's first 256 bytes as noise. The ROM check of the first verify by hand found it. List every ROM read with its program counter at design time, and look for LD H,0 with AND (HL) or LD r,(HL).
- [local: a state saved in the middle of a level] failed: the shadow is filled when the game clears the screen; a build from such a state had none. The build now fills it from the snapshot.
- [deferred Open: reconsider when the next shared-card batch opens] failed: site names that are the start of another name, digit-only parts or fewer than 4 compared bytes failed the first B1 check. Run `selftest.py --rules` and the single-LD A,I audit before it.
- [deferred Open: reconsider when the next shared-card batch opens] failed: the plain build froze in the simulator at its first death sound and read as a build fault: the game calls the ROM's BEEPER, which the Next's ROM continues in a second ROM. Where a game calls BEEPER, bring Sinclair's ROM (`plain_rom: sinclair`) from the start and compare both sides past a sound.

## Friction
- reuse: [none: the runner and preview were enough]
- retries: [none: no counted attempt was lost]
- environment: [none: no environment workaround]
- hand-rolled: [none: nothing was done by hand]
- scratch: [none: no scratch script was kept]

## Technique use
- [none: stage 0 only]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-26 A1, B1, B2 (sprites, hooks, engine, checks); the builds bring Sinclair's ROM.
