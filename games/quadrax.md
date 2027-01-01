# Quadrax (48K, two-explorer block-pushing puzzle, Slovak)

Techniques: `patch.display-atomic-switch`, `patch.restore-speed`

## Next session
Stage: beta release (B2 passed); B3 is optional. Inputs: Quadrax (1994)(Ultrasoft)(SK).z80 sha256 3ac262de453a, rec.rzx sha256 d7ea3b6be806 (the folder's recording 47AMRAK, one level, 12272 frames). Builds: quadrax.nex, quadrax_sprites.nex, options quadrax_nooutline.nex and quadrax_joystick.nex. Start with: `python tools/runner.py -d FOLDER next`.

## New features
- New feature: Joystick plays the game's keys (option)

## Snapshot and start (0b)
48K; PC 0x8F6D (menu loop, after EI : HALT); IM 2, I = 0x3A, vector table of 0xFF (handler at 0xFFFF); SP 0xFFEC; border 0.
Tested in the simulator from the snapshot: the menu waits (1 Start, 2 password, 3 players, 4 and 5 controls); key 1 starts level 1 with both explorers drawn (0xF7D8 runs 282 times in 900 frames). Movement keys are chosen in menu items 4 and 5; not tested.
Plain .nex: tail at 0x5C00, 0x5B00-0x5BFF kept (the game reads 7 bytes there, first 0x5BF0); simulated boot OK.
- Recording proof: 132/165 chunks of Quadrax (1994)(Ultrasoft)(SK).z80 in the recording's start RAM (80%; needs 64): proved, the recording holds the file to process
- Recording choice: the earlier survey used recording 01 (17/165, another start, menu only). The game folder holds recordings 02 to 49, one per level, all proving 127 to 153 of 165; 47 was used (12272 frames of play). More levels can be merged for coverage.
- Recording against file: 2430 bytes differ (buffers, level data, variables, self-modified operands). No cheat seen; 0x8E6C-0x9121 was not read byte by byte.

## Suitability and coverage (stage 0)
Moving figures: yes (two small explorers walk, climb and push blocks on the level screen; blocks and stones also move). Clash measured CLEAR (1.9% of frames).
GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xF7D8 (called once from 0xEA50's loop) OR-plots the explorers straight to the screen: records at 0xFA3A and 0xFA57, stores at 0xF8E9, 0xF8EE (2 bytes wide) and 0xF928-0xF933 (3 bytes wide, gated by 0xF86F).
- observed: 0xF7D8 saves the bytes under the figures (LDIR among 0xFA74-0xFAB6) and calls 0xF977 first.
- observed: 0xE5DD draws tiles (called from 0xE5C4); 0xE4D4 prints characters; 0xE231 writes attributes and 0xE270 pixels once a pass; 0xEC49 composes a small buffer at 0xEBC0 copied by 0xEEE4.
- observed: DI for most of play (3768 interrupts accepted in 12273 frames): no frame pacing, hook time slows the game directly.
- inferred: one pass of the level loop 0xEA50 is one 0xF7D8 call (about 3 frames).
- settled at A1: stones, blocks, keys and what the logic reads (Patch plan).

## Patch plan (STANDARD 4-5)
- Structure (read at A1): level loop 0xEA70-0xEB04: keys (0x9354), explorer 1 (record 0xFA3A) and explorer 2 (0xFA57) move, 0xF7D8 draws both, then stones, lifts, levers and the pulsing spots. 0xF7D8 builds each explorer's 16 x 16 picture (0xF977 shifts an 8 x 16 graphic), waits (0xF81F EI / HALT / DI), rubs the old pictures out with AND NOT, copies one stone piece (0xEEE4) and ORs the new ones in. One HALT a pass; the interrupt handler is a bare return. All tests read the tile map at 0xFB8F (0xF7B8), none the screen.
- Routine 0xF7D8: figure plotter. Evidence: 0xF8E9 LD (HL),A
- Routine 0xF977: back buffer writer. Evidence: 0xF9D4 LD (HL),A
- Routine 0xE5DD: figure plotter. Evidence: 0xE60E LD (DE),A
- Routine 0xE4D4: character printer. Evidence: 0xE527 LD (HL),A
- Routine 0xE231: attribute writer. Evidence: 0xE263 LD (HL),C
- Routine 0xE270: other. Evidence: 0xE294 LD (DE),A
- Routine 0xEEE4: screen copier. Evidence: 0xEEF7 LDI
- Record (0xFA3A, 0xFA57): +0 x and +1 y in pixels, +2 frame (bit 7: direction), +4 action (0 stand or walk, 1 / 2 climb, 5 push, 7 / 8 lift, 10 fall, and others), +5/+6 the address of the operand that holds the picture set (0xF7E8, 0xF802). Sets at 0x7301 0x7384 0x7407 0x751A 0x761D 0x7700 0x7783 0x7866 0x7939: direction byte, length word, then 16 bytes a picture; 121 pictures of 8 x 16, both explorers share them. The game mirrors a whole set in place when the direction changes (0xFA10).
- Census (12,272 frames, 3,768 passes): two explorers every pass, 108 of the 121 pictures shown. Colours under them: mostly bright white, but also bright yellow, cyan, green and magenta (the pulsing spots 0xE231, table 0xF1F1), dark white and yellow: the explorers change colour as they walk, which is the clash.
- Not figures, stay on the ULA: stones while pushed (0xF927 and 0xF955, 3 bytes wide), falling (0xEFC8), on a lift (0xEC17) and dissolving (0xE383), lifts (0xEEE4), levers (0xE609, drawn again every pass with their own mask), sliding doors (0xE832, 0xE8D9). They are blocks of the level: always aligned to it in one axis, drawn whole, and where they rest they take the cell's colour as every tile does.
- Settled at A1: hook.updates_visible_image true (0xF8E9 LD (HL),A); render.composition.xor false (0xF8E8 OR (HL)); render.target.back_buffer false (0xFA00 OR 0x40: screen addresses); render.paints_figure_attributes false (0xE263 LD (HL),C writes the spots only); mem.hook_page_slot_free true inside the hook (0xF821 DI: no interrupt until the next pass); screen.gameplay_reads_figure_pixels false and screen.gameplay_reads_figure_attributes false (0xF7CC LD DE,0xFB8F: the map); sprite.working_set_fits true (two explorers, 4 tiles of 16 x 16 shown at once); exec.game_reads_r false (no LD A,R in the code that ran).
- Design: eight one-byte sites stop the explorers' paint and keep the time: the four stores of the rub-out (0xF827, 0xF82E, 0xF865, 0xF86C) and the four of the draw (0xF8CF, 0xF8D4, 0xF8E9, 0xF8EE), LD (HL),A becomes CP (HL), 7 T and the same access; every flag is set again before it is used. The stone parts of the routine stay as they are. One hook sets both explorers from their records at the top of the frame, together with the game's own draw: designed for the wait itself (0xF81F), moved at B2 to the LD IX,0xFAB4 at 0xF8A6, between the rub-out and the draw. Three more end the show (changed at B1): 0x9529 (the screen cleared for a level: sprites off), 0xEB59 (level done) and 0xE1DC (back to the menu): there the last pictures go onto the screen as the original left them, then the sprites go off.
- Pictures: each 8 x 16 graphic gets a 1-pixel ring, so 10 x 18: two tiles, one above the other. 121 pictures would need 242 patterns, more than the 128 there are, so they lie ready in data pages (144 bytes each) and the two in use are sent every pass, 288 bytes at 28 MHz, before the beam reaches the picture. Mirroring by the sprite's own flag, from the direction bit, so the game's mirroring in place does not matter.
- Hook memory: no state at all: the hooks lie in the alt ROM image, three 8K pages hold the pictures, mapped in slot 5 with interrupts off and put back. The entry stubs lie in the spare part of the ROM image, 0x386E-0x3AFE only: the interrupt vector is read from the ROM bytes 0x3AFF and 0x3B00 (I = 0x3A), which must stay 0xFF. Not free although never touched in this recording: 0x7AAC-0x8B50, 0xA440-0xBFFF, 0xC000-0xDFE8 (texts and the other 49 levels).
- Stack: 0xFFF0 down, lowest seen 0xFFD0; the hooks use at most 6 bytes of it.
- Timing: the work between two HALTs is 188,176 T at least, 196,400 T in the median, 237,031 T at most; under 209,664 T a pass takes 3 frames (3,109 passes), above it 4 (658). The hook adds about 1,500 T with a new picture for both, 300 T without; 24 of the 3,767 passes lie that close under the limit and would take a fourth frame: expected pace 0.99 or better. Room to give back if needed: the rub-out and draw loops for the explorers are 9,000 T of work that no longer shows anything.
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0xF8E9 LD (HL),A writes the shown screen; both explorers change in one burst after the HALT at 0xF820); patch.whole-altrom-image (the vector is read at 0x3AFF). Rejected: optimise.pattern-cache (chosen at A1; 4 tiles are sent every pass at 0xF8A6, no cache needed); patch.xor-overlay-keep-ula and patch.xor-shadow (0xF8E8 OR (HL), no XOR); patch.scratch-redirect (no buffer); patch.pace-limiter (the HALT at 0xF820 keeps the pace); patch.isr-deferral (the handler is empty); patch.figure-glide (17 updates a second; an explorer pushes stones that are drawn at the game's pace, he would part from them); patch.pixel-ownership (the levers and stones are drawn whole each time).
- Nearest finished game: Chuckie Egg (figures ORed straight on the screen with no mask, stores taken out, sprites set from the records). Differences: one routine draws both figures after a HALT, so one hook is enough; more pictures than pattern memory; the mirror flag instead of mirrored pictures.
- Blitter evaluation: CPU: 96 bytes a frame in blocks of 144 (two pictures a pass, a pass is 3 frames or more, by OTIR at 28 MHz), below the crossover (docs/DDMA.md); no copy or fill to gain from.
- Default 1: both explorers are sprites, solid inside their shape; 0xF7D8 has one caller (0xEAE9).
- Default 2: the level, stones, lifts, levers, doors, spots and texts stay on the ULA.
- Default 3: the original has no order (OR); explorer 1 in front of explorer 2, both in front of the level.
- Default 4: one fixed colour per figure from a table in the build: explorer 1 dark white, explorer 2 bright cyan (a colour of the pulsing spots and the game's boxes). Two players: each his own. Provisional.
- Default 5: sprites off when a level is drawn, done or left for the menu. Corrected at B1: the break menu and the message after a loss write screen row 23 only and the original leaves the explorers on show, so they stay.
- Blinking (found at B1): the game blanks the picture of an explorer every second pass, 16 passes long, when he is chosen (0x5CCE and 0x5CCF: 0xAF, put at 0xF9B2 as XOR A). His sprite is hidden in the same passes.
- See-through effect: yes: the explorers are ORed (0xF8E9, no mask), the ink of levers and spots shows through and they wear the cells' colours (six colours counted). Kept as the NXC option `Original see-through`, off: the original's paint with the sprites off
- Player colour: dark white
- Player figure: frame 5664, 224,72-231,87: explorer 1, record 0xFA3A (x 225, y 72 at frame 5662), walking while explorer 2 stands still
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour for both: they are single colour and stand against white stones and levers. NXC option `No figure outlines`, off
- Figure mask: none
- Figure colours: by type: explorer 1 and 2 share all pictures and are told apart by their record (0xFA3A, 0xFA57)
- Attribute squares: kept: the pulsing spots (0xE263) are the level's teleports, 2 x 2 cells of scenery the explorers stand on, not a figure's; none are written for the explorers
- Paint names from the start: RECOLOUR (explorer1, explorer2), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; the tile map at 0xFB8F is the hook for a later ground paint).
- Controls: P right, O left, Q up, A down, M use a lever, ENTER changes explorer with one player (read at 0x936F-0x93AF; the menu redefines them by writing those instructions, and the recording plays with other keys); player 2 on 0 and 6-9 (0x93FB). No Kempston read: the option `Joystick: keys` (right=P, left=O, up=Q, down=A, fire=M) is built, off by default; it holds for the keys the file starts with.
- Pace start: 20-28:2; 60-65:D; 85-90:I; 110-115:O; 135-140:D; 160-165:A; 200-206:ENTER; 240-248:1; 330-333:ENTER
- Pace keys: O
- Pace scene: the password DIODA (menu 2) opens level 6: explorer 1 stands on a pulsing teleport, explorer 2 is chosen (he blinks) and pushes a stone to the left. Level 1 shows two colours only and nothing moves.
- Pace pass: 0xF7D8
- Not covered: 13 pictures and the levels this recording does not show (it plays one of 50): same routine and records, so no other design; the folder's other recordings can be used in B2.
- Joystick: keys:right=P,left=O,up=Q,down=A,fire=M: the game's start keys (0x936F-0x93AF); it reads no joystick itself
- Design asks: see-through, outlines, colour none, items
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-22, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; 4 moments, pace 1.00 (simulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-22, B2 passed on the agent-judged look (4 moments, pace 1.00 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Sites: 0xF8A6 JP e_fig; 0x9529 JP e_new; 0xEB59 JP e_done; 0xE1DC JP e_quit; eight stores 77 -> BE. Hooks 0x386E-0x3A21 in the alt ROM image, register block after it; 0x3AFF and 0x3B00 stay 0xFF. Pictures in pages 25-27, start-up tail at 0x5C00 (system variables, unused).
- Proof: the build in step with the original over the whole recording (3,768 passes): registers, all memory outside the screen pixels, every attribute and every figure pixel equal. Unit cases: every picture in both directions for both explorers against the original's own drawing. The 48 other recordings of the game (every level played) ran the same way: 66,606 passes and 4.8 million figure pixels in all, no difference; 13 pictures (the melting set and the last of four others) are shown by none, only by the unit cases.
- R: given back exactly at every hook (the game never reads it).
- Scenery: the original's rub-out also takes pixels of ladders and levers behind an explorer until they are drawn again; the build keeps them (at most 18 pixels at a time).

## Results
- Default 1: met: 0xF7D8 has one caller and both explorers are sprites in every pass they are shown (unit cases: all 121 pictures, both ways); 0xE5DD draws the levers, scenery.
- Default 2: met: screen and attributes equal the original's outside the explorers' pixels after all 66,606 passes compared.
- Default 3: met: the original ORs both, no order; explorer 1 has the higher sprite numbers and is in front.
- Default 4: met: palette offset 0 for explorer 1 (dark white), 1 for explorer 2 (bright cyan), fixed in the hook; checked in every unit case.
- Default 5: met: no sprite after a new level, a finished level or the way to the menu (unit cases and every level change of the recordings).
- Verify: the whole recording in step, 12,273 frames, 3,768 passes, 263,588 figure pixels; negative controls 10 of 10.
- Visible colour: every attribute byte equal after every pass; 19,305 cells under the sprites' figure pixels checked, 0 hold a figure colour; the original 0 (it never writes a colour for the explorers).

- Look moment 1: frame 634, level 6. Before: explorer 1 on the teleport is green, explorer 2 beside the stone bright white. After: explorer 1 dark white, explorer 2 bright cyan, both whole, same place and pose; stones, teleports, lever and bricks unchanged.
- Look moment 2: frame 934. Before: explorer 1 is yellow now. After: he keeps dark white, explorer 2 bright cyan; the room the same.
- Look moment 3: frame 1234. Before: explorer 1 green again. After: both explorers keep their colours, whole, no pixel missing at the brick edges.
- Look moment 4: frame 1534. Before: explorer 1 is yellow. After: dark white, no coloured cell round him, nothing left behind.
- Looked at besides (the recording, original beside build): walking, pushing a stone, pulling a lever, climbing through a hatch, climbing a step, the teleport's sparks: same shapes in the same places, levers and hatches whole behind them.

## Pacing measurement
- Hook after the rub-out: once a pass (0.31 a frame), about 1,150 T; the sprites are set at most 7,293 T after the frame interrupt (the picture starts at 14,336 T; interrupts are off, so the distance is the rub-out's own length); the other three hooks run only when a level starts or ends.

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [kb lesson.check-patch-sites-for-self-modification] failed: the design read the figure routine and missed that the byte 0xF9B2 is written with an instruction that blanks the picture: an explorer that blinks when chosen would have been shown steadily. Evidence: 0x932F-0x9350. Warning sign: an operand or opcode written into a drawing routine that the design does not explain; list them all at A1.
- [kb lesson.other-screen-writers-hide-figures] failed: the design hid the figures for a menu and a message that write one text row only; the original leaves them on show. Read what a menu writes before hiding for it.
- [kb lesson.r-fixup-keeps-interrupt-counts] failed: a hook that takes the game's EI / HALT / DI holds the HALT inside the hook; R then depends on how long it waits and no check can prove it was given back (the divergence check says unknown at every pass). A site a fixed time after the wait, with interrupts off, gave exact R and kept the wait the game's own. Cost: one move of the hook at B2. Warning sign: an interrupt taken inside a hook.
- [local: a picture layout, useful with run-time mirroring only] worked: the picture centred in the 16-pixel sprite (4 clear columns each side), so the mirror flag turns it in place and one x offset serves both directions.
- [local: this game has room in time for it] worked: two small patterns sent every pass need no state, no cache and no hook variable (about 1,000 T a pass at 3.5 MHz time).
- [local: a property of this game's recordings, not a method] failed: recording 01 of the folder shows only the menu and does not hold the file (17/165); choose a recording by the content proof and by what it plays.
- [local: simulator key probe, specific to this snapshot] worked: key 1 at the menu starts play.
- [local: this game's vector lies in the ROM where hook stubs usually go] worked: reading where the interrupt vector is fetched (I = 0x3A: 0x3AFF, 0x3B00) before choosing the hook span in the ROM image
- [local: the clash measure of this game reads low] worked: counting the attributes under the figures' own boxes (six colours) showed the clash that the 1.9 % measure hides
- [local: Quadrax keeps its 121 pictures 144 bytes each in data pages] worked: startauto rects, one 16 x 18 rect per picture and the set name as kind (the sparks have no outline), solved all 121 with no dots of our own.

## Friction
- reuse: [doc docs/ENGINE_CONTRACT.md §Verify loop] the engine follows the step-by-step replay of another library-figure game's engine (twin machine, port reads handed over); docs/ENGINE_CONTRACT.md does not show that shape, tools/templates/verify_contract.py only the per-site one
- retries: [none: B1 and B2 passed the counted check at the first attempt]
- environment: [none: no git or harness workaround was needed]
- hand-rolled: [tool nexclash/pacerun.py] a viewer that runs a key schedule and shows the screen at given frames, to find a level with moving things for the look (a password typed in the start keys); dropped
- scratch: [none: scratch scripts dropped, the verifier holds what they proved]

## Technique use
- patch.display-atomic-switch: used (both explorers in one burst after the game's own wait)
- patch.whole-altrom-image: used (hooks at 0x386E-0x3A21; 0x3AFF and 0x3B00 stay 0xFF)

## Lesson use
- lesson.nop-stores-keep-timing: used
- lesson.incremental-draw-engines: used

## Stage log
- 2026-12-23 stage B1 (hooks, engine, boot check; attempt 1).
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage A1 (design: both explorers as sprites from their records, one hook at the HALT).
- 2026-12-23 stage B2 (full verifier; hook moved after the wait; counted check passed at the first attempt).
- 2026-12-23 stage B2 (stage close: B2 passed at the first counted check): survey skipped: survey entry written at intake, unchanged since.
- 2026-12-31 1.1: the 121 pictures are made at start-up from the player's copy (nexclash/startauto.py, docs/profiles/quadrax_pictures.json); derived: pictures 17,152 bytes before, 0 after.
