# Batman: The Caped Crusader, A Fete Worse Than Death (128K, comic-panel adventure)

Techniques: `patch.display-atomic-switch`, `patch.preserve-r`

## Next session
Stage: B2 2026-12-23 (beta 1.1; 1.0 withdrawn). Open: a board test, the owner's look, then B3 (the full replay and stamp). Inputs: batman_the_caped_crusader.z80 (the recording's start state), batman_the_caped_crusader.rzx (64808 frames, person), file to process the "A Fete Worse than Death" tape. Start with: `python tools/runner.py -d FOLDER next` (stage B3).

## Snapshot and start (0b)
128K, PC 0x93F4 (interrupt handler), IM 2 (I=0xFE, vector via 0xFFFF and 0xFFF4 to 0x93F4), SP 0xFFEE, border 0, 7FFD 0x10 bank 0 at C000. The snapshot is on an interstitial screen before the menu. Plain .nex: start-up tail in the alternate ROM (0x3C98), 0x5B00-0x5BFF kept; the engine's own boot check compares every byte of RAM. (Beta 1.0 had the tail at 0x5C00: withdrawn, see Lessons.)
Start keys (tried in the simulator): 1 takes Keyboard on the menu and play starts: `200-215:1` (dry run pass, 196 passes of 0xB57F in 600 frames).
B2: menu line 3 (keys 6 left, 7 right, 0 fire) with 7 held walks Batman through the first three panels; with menu line 1 the held keys left him standing.
File to process: the named tape Batman - The Caped Crusader (1988)(Ocean).tap is not among the game's files; used "A Fete Worse than Death" (1988)(Ocean).tap: the part the recording plays (155 of 185 chunks, against 38 of 187 for the other part).
- Recording proof: 155/185 chunks of Batman - The Caped Crusader - A Fete Worse than Death (1988)(Ocean).tap in the recording's start RAM (84%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (Batman, villains, thrown items). GATE: OK - every CALL site to the top plot routines in code that ran was reached. No open calls.
- Decision: suitable
Recording of the file to process: proved by content (155 of 185 chunks).

## Observations (basis; scope: this recording)
- observed: frame draw at 0xB575-0xB58B: CALL 0xB3E3, a delay loop (LD B,0; DJNZ) at 0xB578, CALL 0xA21F (copier, LDI runs, buffer 0x8000-0x8DFF to screen), CALL 0xA639, 0xA874, 0xA42B, 0xB430, 0xA820. So figures are drawn to the screen after the copy.
- observed: 0xA639 calls 0xA65B for up to three figure slots (table pages 0x90; slot selectors L=68, 73, 78); 0xA65B writes R (LD R,A at 0xA66C) from the figure record and branches (0xA763). 0xA874 (OR plotter, 4 rows, SP 0xE22E) and 0xA4CB (OR plotter, SP 0x8000, 8 rows) are small plotters.
- observed: the game reads LD A,R and tests its sign at 0x9D78-0x9DAE, 0xA5E4, 0xA6CF, 0xA7A5 and writes R at six sites: R carries a flag. 96 instruction bytes are rewritten during play (0x8033 up, by 0xA2B7 and 0xB11A). Printer buffer read before written. No 7FFD paging write after start. Untouched in the first 15000 frames: 0x5FE8-0x687F, 0x6B10-0x7208, 0x7389-0x78F5.
- observed: figures show 2-3 inks of the scenery cells (the survey's colour measure).
- inferred: 0xA65B is the plotter for the player and villains, one hook point for all large figures; which slot is Batman is not told.
- unknown: what 0xA874 and 0xA4CB draw (items, effects); the R flag meaning; later rooms beyond the 15000 frames surveyed.
- observed (A1): slot 1 (0x9044, from 0x9013) is Batman, slots 2 and 3 are the villains; the figures are drawn after the panel copy that wipes them, 3 frames a pass; empty slots cost the same time as drawn ones through 0xA648.
- observed (A1): 0xA874 is the door frame drawn in front of the figures; 0xA820 the small ground figures; 0xA42B the batarang; 0xA4CB the status screen's hand.

## Patch plan (STANDARD 4-5)
- Routine 0xA65B: figure plotter. Evidence: 0xA7B0 LD (HL),A
- Routine 0xA42B: figure plotter. Evidence: 0xA45A LD (HL),A
- Routine 0xA7E6: figure plotter. Evidence: 0xA7EA LD (HL),A
- Routine 0xA874: figure plotter. Evidence: 0xA897 LD (HL),E
- Routine 0xA26D: back buffer writer. Evidence: 0xA2B7 LD (HL),A
- Routine 0xB430: other. Evidence: 0xB454 LD (HL),E: Robin in his bonds in the last room, two 32 x 48 pictures stored whole with their background at one fixed place (0x502F): scenery, not a moving figure
- Routine notes:
  - Order of a pass (0xB56F to 0xB5CD): controls and sound 0x9DC8, wait 0x9CB8, scenery animation in the buffer 0xB3E3, wait 0xB578, copy of the whole panel 0xA21F (0x8000-0x8DFF, so every figure is wiped), three figures 0xA639, doorway 0xA874, batarang 0xA42B, Batcave screen 0xB430, small ground figures 0xA820, then the logic.
  - 0xA21F is the panel copier (no `Routine` line: its run of LDI at 0xA22D-0xA264 is switched on by the panel's width, and the start snapshot holds NOP there; the game writes LDI in play).
  - 0xA65B, called for table slots L = 68, 73, 78 (records at 0x9044, 0x9049, 0x904E): [graphic word][x][y][bit 7 mirrored, bit 6 narrow, bits 0-5 pairs of lines]. First record: Batman (his object at 0x9013: x, y, picture number); the other two villains (0x9019, 0x901F, with 0x9018 / 0x901E bit 7 = absent). Panel origin 0x8E33 (x) and 0x8E34 (y), panel size 0x8E35 and 0x8E36. 32 x 48 pixels (crouching pictures 40 and 32 lines), (mask, data) pairs, even lines left to right, odd lines right to left. x is cut to a byte column; the picture itself is chosen by x bits 2 to 4 (0xA5D1), so a fine position is already in the graphic. Pictures 26 and 27 (climbing) have bit 6 set and go through 0xA763: 3 bytes a line, 48 lines, 288 bytes a picture, cut at the panel's top or foot by the height.
  - The stores at 0xA6DB-0xA74B are NOP or LD (HL),A by turn: 0xA628 puts all 16 back, 0xA68C and 0xA6A7 take columns out at the panel's sides. No patch goes there.
  - 0xA648 is the game's own wait for a slot that is not drawn (LD BC,0x015E, JP 0x9CBC, about 9,100 T, against 9,173 T for a draw): skipping a draw needs no new timing.
  - Mirrored pictures (record bit 7 with R bit 7 set at 0xA5E4) are copied to 0xF980, 0xFB00 or 0xFC80 each pass; the source stays at HL when 0xA5E3 is reached, so the pattern key is source address and direction, never the copy's address.
  - 0xA874: door frame (0x900F bit 5, 36% of the play sampled): 32 pixels wide, a top of 8 lines and two posts of 8 pixels at the left and right, stored over the figures: a figure in a doorway stands behind it.
  - 0xA42B: the thrown batarang (0x9024 = 0 while it flies), 2 bytes wide. 0xA820: up to four small ground figures (0x91CE: state, x; bit 7 = absent), 24 x 12 pixels, graphics at 0xE840 or 0xE960 by room; Batman's low blows hit them (0xBB1F). 0xA4CB: the hand on the status screen.
- Checked over the whole recording (64,808 frames, every third sampled): 34 different pictures in all (66 with the mirrored ones), 24 of them Batman's, 10 for the two villains (4 of the man in striped trousers, 6 of the man with the balloon); no graphic address was reused for other bytes; 111 rooms; the pass is 3 frames at 2,164 of 2,205 passes in frames 1-9,000. No game logic reads the screen: its only readers are the plotters' own read-modify-writes, the clear 0xE59F, the text 0x9B53 and the status hand 0xABB6.
- Design: three figures, batarang and small ground figures become sprites on an untouched panel. Each plot becomes a log entry and the game's own wait; after the third slot the hook shows the frame's sprites (six 16x16 4-bit sprites a figure) from a pattern cache, later in front as drawn: Batman, villain, villain, door frame, batarang, small figures. The panel copy wipes nothing any more, so figures also stop flickering against the beam. The hardware clip window is set to the panel (0x8E33 to 0x8E36), which does the cutting at its sides to the pixel.
- Door frame: also shown as sprites (top and two posts, taken once from the graphic at 0xE22E, colour from its own attribute cells in the panel, which the game sets), in front of figures, and still drawn on the ULA.
- Hooks (as built; docs/sites): 0xA6BA and 0xA78C (`e_fig`, `e_nar`: past the game's own cutting, before the drawing, so its switched stores at 0xA6DB-0xA74B change as in the original; A1 had 0xA65B), 0xA5E3 (`e_src`: the graphic before it is mirrored), 0xA44E (`e_bat`), 0xA869 (`e_small`), 0xB58E (`e_show`: 0xAABD, then the pass's sprites and the clip window in one burst). The places where figures go, each in the frames of the original (`leave_event`): 0xAE64 (`e_old`: the hatched panel is copied over the old one, 2.5 frames after 0xAE52 begins to make it; eight lines at a time, the clip window follows), 0xAFE9 / 0xB01A (`e_round`, `e_next`: the fade before every other screen, six frames: the sprites lose the cells it took), 0x9BF6 (`e_fill`: all cells in one colour: the fade's end, the end of a game), 0xAEF1 / 0xAF02 (`e_msg`, `e_box`). A lost fight or life has no place of its own: the figure's record is empty and the next pass shows none.
- Scenery colours: 0x5B00-0x5C7E, one attribute byte a block number, read by the panel builder (0xA2A6 LD A,(DE), DE = 0x5B00 or 0x5C00 + number; the high byte is set by the room) and never written. Block numbers from 0x100 up (0x5C00 on) belong to 17 panels of the fair and the big wheel (rooms 1-3, 17-19, 32-35, 38-44); the recording is there first at frame 35,598 of 64,808 (12 minutes in), and from then on it builds 59 panels with them.
- Message boxes ("you now have the ...", 24 in the recording): always cells 6-25, rows 8-16. `e_msg` at 0xAEF1 cuts the sprites under the box into pattern halves no sprite shows; `e_box` at 0xAF02 shows them so when the box has been filled.
- Pace: 3 frames a pass, held by the sound loop that waits for the interrupt's flag in R (0x9D78, 0x9D90) and by fixed waits; the part with interrupts off lasts 65,500 to 118,000 T and must stay between one and two frames. Every hook waits for what the drawing it replaces took, less its own time (`burn`; the first figure also pays for `e_show` and the door frame). A fade round with 30 sprites and more on show takes up to 25,000 T longer than the original's 35,000, still inside its frame.
- R: bit 7 is the interrupt's flag and the figure's direction; hooks never run LD R,A and never cross the EI at 0x9D55. The low bits are not tested by the game.
- Memory: ROM 1 selected (7FFD 0x10), no paging after the start, IM 2 handler in RAM at 0x93F4. Hook code in the alternative ROM image 1 (0x2800-0x3138), state page 21 at MMU slot 0 inside a hook, pictures in Next pages 40-46 (the hidden half of a figure's 12 patterns gets a new picture), page 47 the patterns that never change; the cutting reads them at slot 3. Nothing in the game's memory. Start-up tail (0x3C98-0x3CCC) and its registers (0x3CCD-0x3CE0) in the same ROM image, where the 128K's ROM 1 holds zeros; the loader's bytes at 0x5B00-0x5BFF are put back.
- Chosen (as built: no pattern cache, a hidden and a shown half of 12 patterns a figure are enough for three figures): patch.preserve-r (exec.game_reads_r true: 0xA6CF LD A,R tests the direction flag, 0x9D78 the interrupt flag); optimise.pattern-cache (sprite.working_set_fits true: 18 patterns a pass, 34 pictures in the whole recording); patch.display-atomic-switch (hook.updates_visible_image true: one screen, sprites replaced in one burst at 0xB58E). Rejected: patch.scratch-redirect (the game has its own wait for a slot not drawn, 0xA648, so nothing needs to be drawn elsewhere); patch.timed-side-effect-replay (the hooked plots make no sound).
- Blitter evaluation: CPU: about 400 bytes a frame in blocks of 128 to 1,536, below the crossover: one new picture a pass on average (16,149 in 16,156 passes; at most 3 x 12 patterns of 128 bytes = 4,608 bytes in a pass of 3 frames) by OTIR at 28 MHz, about 340 T of 3.5 MHz time a pattern, inside the 9,173 T the drawing it replaces took, and 315 attribute bytes a pass (about 830 T). Calls a pass: 1.9 figure hooks on average (3 most), 0.1 batarang, 0.24 ground figures (4 most), one e_show. The panel copy (38,900 T) stays the game's own LDI run: its length sets the beam position of all that follows.
- Engine note: not the engine of the 1989 film game (batman_the_movie): that one draws masked parts into a buffer at 0xF000 before the copy, this one draws whole figures of 32 x 48 on the screen after the copy, with R as a flag and pictures by panels.
- See-through effect: yes: the figures (0xA65B) are masked shapes that take the ink of the cells behind them (attribute). kept as an NXC option (`Original see-through`, off on every menu); the default build stays solid
- Player colour: dark white
- Player figure: frame 8193, 129,56-153,102: Batman; the first record (0x9044) is filled from his object at 0x9013, whose x follows the keys, 132,56 on the screen at that frame
- Figure outline: shape: the game's masks clear the body only, with no surround (0xA7AE AND E); 1 pixel is added outside the body, up, down, left and right neighbours only, one fixed colour, black: pattern data alone (figpaint)
- Paintable: figures ink 1, inside 2, outline 3, 4-15 free; door (bare) 1, 2; item cells not figures.
- Body and holes: the game's own mask planes (0xA7AE AND E with the mask byte): clear bits are the body, set bits (between the legs, under the arms) stay open
- Colours: set bits (ink) of a body get the figure's fixed colour, clear bits inside the mask black, as drawn. Batman dark white, batarang bright white; man in striped trousers (pictures 32 to 35) bright yellow, man with the balloon (36 to 39) bright cyan; small ground figures bright green. Table by picture number, one entry a type, for painting. All are colours the game shows in its panels and status screen.
- Items: up to four in a panel (table 0x902C), drawn by 0xAABD at the end of every pass (1,548 times in the recording; A1 said "in the status screen only"): 16 x 8 pixels stored whole over the figures, with their two cells' colours, the paper black and red by turns (0x900B bit 1), the game's sign for "take me". They stay on the ULA as the game draws them, and the same picture is shown as one sprite in front of the figures, so the order is the original's.
- Paint: `RECOLOUR`, `COLOURS`, `colour_identity` (picture number), `scenery_map` from the first build: rooms are built from 4 x 4 cell blocks by 0xA26D, room number at 0x8E4C.
- NXC options: `Original see-through`; `No figure outlines`. (`Player in game colour`, planned at A1, is left out: the game gives Batman no colour of his own; the first option shows him as the original does.)
- Controls: the menu has keyboard, Sinclair-style keys and Kempston (0x9CED IN A,(31)); nothing to add.
- Figure colours: game: items, door frame: both are the game's own scenery cells, drawn on the screen as before; their copies in front take the cells' colours (0xAB22 writes an item's two cells every pass, paper black and red by turns; 0xA98D sets most door frames to bright white, the others keep the wall's cells)
- Attribute squares: kept: items: their pictures fill two whole cells and the black paper is part of the picture (the shades, the mask); the game itself blinks that paper red, 0xAB15-0xAB24, as its sign that the thing can be taken
- Default 1: met: Batman, both villains, the batarang and the small ground figures are sprites, solid inside their masks (every pixel compared at every pass).
- Default 2: met: panels, captions, message boxes, status screen, items and end cards stay on the ULA: screen and attributes equal to the original's own run without its figures at every pass (visible colour cells still holding a figure colour: 0).
- Default 3: met: the game's order, later in front: Batman, villain, villain, door frame, batarang, ground figures, items (fixed places in the sprite list; the model lays them in the game's drawing order and compares every pixel).
- Default 4: met: one fixed colour per figure type from the hooks' own palette, Batman dark white (FIGPAL; compared at every pass).
- Default 5: met: sprites off on the menu, the status screen, while a panel changes and on the end cards (0xAE64, 0xAFE9, 0x9BF6: with the original's figures, neither before nor after them); cut under message boxes (0xAF02); off in the rooms the original shows in one colour (0xA9EF: dark with no torch, dazzling with no shades), where it hides every figure.
- Design asks: effects, see-through, outlines, unconvertible, items
- Unconvertible: the end cards' figures (0xA6BF called at 0xB36D and 0xB5F4) and the Batcave screen's moving picture (0xB430) stay as in the original; both stand still or belong to the scenery.
- Not covered: the other part of the game (A Bird in the Hand) is another file; its sites must be found by content. Robin (0xB430) is drawn over the figures by the game; in the build a figure crossing him is in front.
- Pace start: 200-215:3
- Pace keys: 7
- Pace pass: 0xB57F
- Fair and big wheel (build ee4106a7, not reached by the four moments): all 17 panels started from the recording's own states in an emulator, original, plain and default build side by side, beta 1.0 and 1.1: in 1.0 each has wrong scenery colours, in 1.1 each has the original's.
- Look moment 1: (build ee4106a7) the same cave panel as the original; Batman walks right at the dark opening, a step on from the original's picture, solid dark white with a black edge and the cape black; little contrast with the light grey rock, as in the original; nothing left behind
- Look moment 2: (build ee4106a7) the same panel; Batman stands at the right edge, whole and in one colour where the original turns part of him bright white; the door frame is shown, the original's picture is caught before its frame is drawn; machines, rock and the two grey panels behind have the original's colours
- Look moment 3: (build ee4106a7) as moment 2, 300 frames on: Batman solid at the edge, the chair in the doorway, nothing changed or left over
- Look moment 4: (build ee4106a7) as moment 2, 600 frames on: Batman solid in the same place, the door frame steady, scenery and old panels as the original's
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 586, (96, 80): look there); h not judged: no figure of the original could be told from its scenery at any moment (7 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)

## Lessons
- [local: the count needs this game's own object tables, no shared tool reads them] worked: sampling the object records every third frame with the fast (C) simulator gave the picture count of the whole 64,808-frame recording in 11 seconds, where the traced census takes minutes for 9,000 frames.
- [local: survey evidence line of this game only] failed: the survey's evidence for the plotter named 0xA6DB as a store, but the snapshot holds NOP there: the game switches 16 stores on and off to cut figures at the panel's sides. Sign: the survey's list of rewritten instructions; the evidence line now names 0xA7B0.

- [kb lesson.bound-check-partial-plots-and-hook-site-writes] worked: a hook placed after the game's own cutting leaves its switched stores exactly as the original has them (A1 had the plotter's entry, 0xA65B).
- [kb lesson.divergence-classes-timing-or-hook-fault] worked: the general divergence check refuses 128K games; running a pass on to the next one with interrupts, and the original against itself with scrambled dead registers, took its place.
- [kb lesson.hidden-sprite-keeps-five-attribute-bytes] failed: a hidden sprite sent with bit 6 of its fourth byte clear took 4 bytes, so the block after it was read a byte early (one stray tile, first build, found by the pixel check in the first 700 frames); hidden entries keep bit 6 set.
- [local: the count of this game's own drawers over its recording] failed: A1 said the items are drawn in the status screen only; a count of every caller of each drawer over all 64,808 frames (5 minutes) showed 1,548 item draws in play, over the figures.
- [local: this game's random number is turned in its hiss sound] failed: B2 the 20000-frame verify named the random number at 0x8E03 in 10 passes: the hiss loop turns it once a round until the interrupt, so 100 T decide one round; the check now turns the other side as often and then asks for the same number.
- [local: the door frame's copy as sprites, seen beside a figure] failed: B2 the look's item h called 28 pixels between Batman and the door frame a filled gap (keys 7 to frame 620, then 6): the door frame's sprites touch him, the two read as one figure, and the ground between them as its gap; the game's own mask blanks those pixels. Not worked round in the game; the look uses keys that end away from a door frame. The same look found the copy's black corner pixels touching its white only corner to corner: left out of the copy.
- [kb lesson.fades-need-sprites-off] failed: the first beta build (5f6f8cb8) hid its sprites at 0xAE52, where the finished panel is only being turned to hatching in the buffer: Batman vanished 3 frames before the panel did, and six frames before a fade ended. Every check looked at passes and at the state after a hook, none at the frames between; an emulator's single frames showed it. Now original and build run side by side from a panel's last pass, 60 frames as the beam draws them, and the rows in which a figure is seen must be the same.
- [kb lesson.tail-place-needs-no-reader-either] failed: beta 1.0 (8364ad31, and its plain build) had its start-up tail at 0x5C00, "never read or written" in a survey of 15,000 of 64,808 frames. The bytes are 53 colours of scenery blocks: 17 panels from the fair on were shown with code for colours (green, magenta and white patches in the night sky, the big wheel's girders in a chequer of colours; in the plain build the figures there too). The 20,000-frame verify ended before the first of them, and the engine's own boot check left out the very bytes the tail lay on. Now the tail is in the alternate ROM, the boot check leaves out nothing, and a planted tail at 0x5C00 must fail it: no recording needed.
- [local: the time limit of this game's own fade check] failed: the verify over the whole recording ends FAILED on 4 of 1,008 fade rounds (frames 36,206 and 43,739 to 43,741): 3,001 to 3,684 T shorter than the original's, limit 3,000. The build merged as beta 1.0 gives the same four with the same numbers. Nothing shows it: every round ends in the original's frame and the next one waits for the interrupt. The limit is left as it is: B3 has to ask for the frame a round ends in, not for a number of T.
- [local: this game's rooms shown in one colour] worked: reading the routine that fills a room's cells (0xA9EF) showed the rooms where ink equals paper hides every figure; the sprites stay off there, as the original means it.
- [local: the outline option as a second build] worked: figpaint makes the old second build byte for byte.

## Friction
- reuse: [none: survey, dis, refs and dryrun as shipped were enough]
- retries: [kb lesson.tail-place-needs-no-reader-either]: a third build after the merge (verifier-mistake: the boot check excused the tail's own bytes). [kb lesson.fades-need-sprites-off]: one second B2 (verifier-mistake: every check looked at passes, none at the frames in which a panel ends); no counted attempt lost.
- environment: [none: no workaround needed]
- hand-rolled: [none: nothing missing from the toolkit for this stage]
- scratch: [none: screen rendering scripts outside the checkout, dropped]

## Technique use
- patch.preserve-r: used (bit 7 of R is the direction and the frame flag: no hook writes R)
- patch.display-atomic-switch: used (every sprite in one burst at 0xB58E, new pictures in the hidden half)

## Lesson use
- lesson.outline-is-paint-not-code: used
- lesson.nop-stores-keep-timing: no help: the drawing is skipped whole and its time spent in a wait

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage 1 design (plotters, object records, pictures of the whole recording and screen readers read; nothing built).
- 2026-12-23 stage B1 (hooks, engine, sites): see Patch plan "Hooks (as built)".
- 2026-12-23 stage B2 (record, verify, look: beta 1.0).
- 2026-12-23 stage B2 (second build: sprites leave with the original's figures): 1 retry (verifier-mistake).
- 2026-12-23 stage B2 (beta 1.1: start-up tail out of the scenery colours, hooks unchanged): 1 retry (verifier-mistake).
- 2026-12-27: outline and colours are paint; default build as before.
