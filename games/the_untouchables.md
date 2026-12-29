# the_untouchables (128K, Ocean, 1989)

Techniques: patch.clean-scenery, patch.isr-deferral

## Next session
Stage: B1 written, quick verify passed (parts 2 to 5 run on their own from their first pass). Next: the whole recording, JNext speed, pictures in
an emulator that runs NextZXOS. Part 1 is still the original's drawing (see "Part 1").

## Snapshot and start (0b)
128K, IM 2 (I changes from part to part; vector byte 0xFF reaches 0x5B5B, JP 0x72F5), DI at the start state, ROM 1 selected (0x7FFD = 0x10).
The start file is the state in which the game's tape has loaded parts 1 to 3 and asks to stop the tape. It was made from the tape itself (its first
eleven data blocks) and equals the recording's start state in every byte of banks 0 to 6; 7 bytes of bank 7 (the sound's variables) and the PC
(0x6D4C against 0x6D49, the same key wait) differ. The build needs the player's tape as well: parts 4 and 5, and parts a new game loads again, come from it.
- Recording proof: 791/1239 chunks of the tape in the recording's start RAM (64%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
- Moving figures: likely (95% of the first 300 seconds redraw pixel memory)
- Machine-played calls: 0 (the recording is a person's play, 63,359 frames, all five parts).
- Decision: suitable

## How the game is built
Five parts, each a program of its own at 0x8700-0xFDE3 (30,436 bytes on the tape). 0x82AC swaps parts 2 and 3 in from the 128K's banks; parts 4 and 5,
and 2 and 3 after a new game, are loaded from the tape by 0x8200 (called at 0x7623 for the name of a block, at 0x7653 for the block). Every way ends at
0x75DD, which moves the part's first bytes to 0x7700 and starts it. A part draws its scenery and figures into a buffer at 0x8000 and copies the buffer to
the screen at the top of its next pass, in two halves. The view is 18 rows, bright cyan paper, black ink.
Each part has its own drawers (bank 0 while that part runs; the start file holds part 1 there, so the instructions below cannot be read in it):
part 2: 0xC84B men, 0xCAA0 flashes, 0xBD07 bullets, 0xB959 the agent; part 3: 0xC499 and 0xC598 (mirrored), 0xC991, 0xBA22; part 4: 0xC88C and
0xC9DA, 0xB385; part 5: 0xC685 and 0xC784, 0xCB5C, 0xC031. All read pairs of a mask and an ink byte.

## Patch plan (STANDARD 4-5)
- Routine 0x6E90: rectangle filler. Evidence: 0x6E95 LD (HL),A
- Routine 0xA8BB: figure plotter. Evidence: 0xA960 LD (HL),A
- Render model: the drawer's hook adds a picture to a list, in the game's own order; the list becomes sprites between the two halves of the copy of the
  buffer it belongs to. The buffer keeps the scenery without figures. Nothing in the game reads figure dots from it.
- Design: 4-bit hardware sprites, up to 66 at once, patterns in a cache of 128; a cut figure (doorway, screen side, top, portrait) gets cut patterns.
- Where the hooks live: the game writes port 0x7FFD in every pass (0x7395, 0x738B, for its sound), which puts the ROM back into MMU slots 0 and 1. All
  code is therefore in alternate ROM image 1 (0x2000 on), the ROM in force at that moment. A page of variables (slot 2) and the patterns (slot 3) are
  mapped only while a hook runs, with interrupts off; an interrupt that falls due meanwhile is taken at the hook's exit.
- Each part is patched at 0x75DD, whichever way it came. Its tape blocks come from the player's tape held in Next memory.
- Clears without the drawers: the filler 0x6E90 with the view's address (0x5822 or 0x5820) and 28 columns or more takes the sprites off; so does 0x75DD.
- Figure plotters: 0xA8BB-0xA991: part 1's drawer, not converted; 0xC84B-0xC961: part 2; 0xC499-0xC671: part 3; 0xC88C-0xCB71: part 4; 0xC685-0xC871: part 5
- Drawn over figures: 0xB186-0xB236: part 2's portrait, drawn after the figures; the build cuts the sprites where it stands
- New feature: Figures in their own colours in parts 2 to 5
- New feature: Parts 4 and 5 start with no wait for the tape
- New feature: Part 1 keeps the look of the original
- New feature: Light ring round figures (option to switch off)
- Player figure: not told: part 1, where a game begins, is the original's own drawing
- Player colour: dark white: with a warm tint, soft cream (RGB 6,6,5), as the look settled for this game has it; the original gives the agents no colour of their own (black ink on the view's cyan)
- Figure colours: by type: agents soft cream, gangsters soft tan, flashes pale; things (bullets, crates, barrels, bottles, cars seen from the side) black
  on cyan as in the original; dark dots inside a body are a dark shade of its colour. One fixed colour a kind, never read from the screen.
- Figure outline: mask: the artist's own ring of light dots at the edge of a figure stays, in the scenery's cyan with a palette entry of its own; no
  second outline is added. NXC option `No figure outlines` leaves the ring out
- Design asks: outlines, colour differs
- See-through effect: no: every picture has a mask; a dot the mask closes is solid, and gaps between legs stay open (0xC4A2 on reads mask, then ink)
- Clean scenery: possible: with every figure dot put back to background for 6,000 frames of parts 2 to 4 and 2,600 of part 5 no byte of memory
  outside the buffer and the screen differed
- Blitter evaluation: not used: new patterns are few (1 to 4 a pass on average, 34 at worst, 128 bytes each) and go up by OTIR at 28 MHz inside the time the
  original's drawer took
- Default 1: met: every figure, bullet, flash and crate of parts 2 to 5 is a sprite; part 1 is named as the original's
- Default 2: met: scenery, panel and texts stay on the game's own screen
- Default 3: met: sprites follow the game's order of drawing; the later one is in front
- Default 4: met: fixed colours by kind, the look settled for this game
- Default 5: met: a figure shows for the passes the original shows it, with the buffer it belongs to
- Pace: a hook waits on the beam until the time the original's drawer takes has passed. That time is a formula of lines, columns and steps, exact for
  all 64,019 draws of the recording (fourteen drawers; the fifteenth, part 5's bullets, is not reached in it); what a hook runs over is taken off the next ones.
- Chosen: patch.clean-scenery. Rejected: hooks in a page at slot 1 (0x7FFD writes throw it out), a fixed wait a pass (parts 2 and 3 differ by a factor of ten).
- Joystick: none
- Pace start: 100-112:1; 400-412:1
- Pace keys: 6,7,8,9,0
- Pace pass: 0xAE7B

## Exits
IX, IY, the other register set, SP, I and R are the original's at every exit; so are IFF and, at 0xC7B6, the flags (its caller reads them). The rest is left as
it falls. The instruction that writes each before anything reads it (found by running the original with one register turned over at the exit):
- 0xC784: A 0xC775, F 0xC776, BC 0xC7B6, D 0xC794, E 0xC7A6, H 0xC7A9, L 0xC7B1. 0xCACA: A 0xCA43, F 0xCA46, B 0xB27E, C 0xB010, DE 0xBDB6, HL 0xBD77.
- 0xBD36: A 0xBCD6, F 0xBCD9, B 0xB1AF, C 0xBCF6, DE 0xBCEB, HL 0xBCE0. 0xB9B8: A 0x7390, BC 0x7392; F and HL in the sound (bank 7: 0xC947, 0xC94F), DE 0xBD46.
- 0xC4C2: A 0xC374, F 0xC375, BC 0xBCB5, DE 0xBACB, H 0xC398, L 0xC3AF. 0xC5CA: A 0xC374, F 0xC375, BC 0xC42E, D 0xC41A, E 0xC422, H 0xC398, L 0xC3AF.
- 0xC9BB: A 0xC943, F 0xC946, BC 0xBCB5, DE 0xBACB, HL 0xBA94. 0xBA51: A 0xB9D2, F 0xBA57, C 0xBA08, DE 0xBA22, H 0xB9F8, L 0xBA05, B not read.
- 0xC8AA: A 0xC706, F 0xC709, BC 0xC735, D 0xC906, E 0xC90E, H 0xC725, L 0xC728. 0xCA01: A 0xC706, F 0xC709, BC 0xC735, D 0xC7B3, E 0xC7BB, H 0xC725, L 0xC728.
- 0xB39C: A 0xB32B, F 0xB3A3, BC 0xB39F, DE 0xB3A0, HL 0xAED1.
- 0xC6AE: A 0xCB19, F 0xCB1C, BC 0x9250, D 0xC0DB, E 0xC0DA, H 0xC0A6, L 0xC0A3. 0xC7B6: A 0xC574, BC 0xC61A, D 0xC606, E 0xC60E, H 0xC598, L 0xC59B.
- 0xCB85: A 0xBFFA, F 0xBFFD, B 0xBFF8, C 0x7392, DE 0xC061, HL 0xC94F. 0xC060 (never reached in the recording, read from the code): A 0xBFFA, F 0xBFFD,
  C 0xC017, DE 0xC031, H 0xC007, L 0xC014, B not read.

## Part 1
The warehouse (drawer 0xA8BB, six records of 23 bytes at 0xAA6F) is still the original's drawing; its figures vanish into the black and cyan shelves. The drawer is of
the same kind (pairs of mask and ink, 3 or 4 bytes wide, a mirrored branch with its table at 0x9F00, cut at top and bottom by 0xA8ED-0xA933), so it can be converted
the same way. It needs: its pictures listed from the recording and by sight (none is listed yet); its commit place between the halves of its copy; a fifth page of
variables; the cost formula of its two branches; colours to be chosen; and time at start-up, where the pictures of parts 2 to 5 already take 2.65 of the 3.0
seconds allowed.

## Results
- 2026-12-30, quick verify: parts 2 to 5 each played alone from the first pass (700 frames each, five keys in turn): 658 passes, no register, byte or dot
  differs. 2,553 unit cases over all 15 drawers: every picture by every drawer of its kind, at each side, cut at each column, at top and bottom, upside down, under the portrait, with the
  interrupt falling inside the hook. 9 of 9 planted faults caught.
- Drawers' time at 3.5 MHz over those passes: the original's 542,564 T, the build's 534,432 T for the draws measured.
- The start-up makes the pictures in 2.65 seconds from the tape's bytes; the NXC carries none.

## Hardware checklist
1. Part 2: men in tan with a light ring, the agent cream; the portrait covers them when he leans out.
2. Part 3: men cut off cleanly at doorways and windows; no sprite left when the text comes.
3. Part 4 starts with no tape; the view scrolls and figures stay with the stairs. The stand-off at its end shows both men.
4. Part 5: the fall at the end. Then a new game: part 2 comes again.

## Lessons
- [kb lesson.7ffd-write-maps-rom-over-slot-1: the sound call of every pass] failed: hooks planned in a page at slot 1 would have been thrown out by the sound call of every pass; the alternate ROM image holds.
- [kb lesson.drawer-time-as-a-formula: fourteen drawers of four parts] worked: lines, columns and steps between characters give a drawer's T with no error, so each hook can pay it back itself.
- [kb lesson.displaced-loop-entries: an unlisted man given back to the game] failed at first: three drawers jump back into their own first bytes, so the patched jump must be taken out while they run.
- [local: the portrait's side in part 2 is a variable the game moves on after drawing] failed in the checker: the game moves its variable after drawing; the place must be read when the portrait is drawn.

## Friction
- reuse: [local: tape_place, startpics, hlib_late and the unit case scaffolding were taken as they are]
- retries: [local: the start-up picture recipe was shortened from over 5 to 2.65 seconds; cost 3 runs]
- environment: [none: nothing beyond a full shared gate]
- hand-rolled: [local: free runs of parts that a short recording does not reach]
- scratch: [local: trace scripts stay outside the repository]

## Technique use
- patch.clean-scenery: used: the buffer keeps the bare scenery under every sprite
- patch.isr-deferral: used: an interrupt that falls due inside a hook is taken at its exit

## Lesson use
- [none: no approach taken from another game failed in this stage]

## Stage log
- 2026-12-30 B1: hooks for parts 2 to 5, start-up pictures, tape from memory, verify, unit cases, planted faults, painting, outline option.
