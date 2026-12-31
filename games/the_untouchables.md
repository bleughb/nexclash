# the_untouchables (128K, Ocean, 1989)

Techniques: patch.clean-scenery, patch.isr-deferral

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Pace 0.993 of the original's speed on the emulator, a little under 1.00.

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
Part 1's drawers: 0xA8BB (six records of 23 bytes at 0xAA6F: men, evidence, arrows; both ways a man faces) and 0xB1EF (twelve bullets at 0xB23F).
Each part has its own drawers (bank 0 while that part runs; the start file holds part 1 there, so the instructions below cannot be read in it):
part 2: 0xC84B men, 0xCAA0 flashes, 0xBD07 bullets, 0xB959 the agent; part 3: 0xC499 and 0xC598 (mirrored), 0xC991, 0xBA22; part 4: 0xC88C and
0xC9DA, 0xB385; part 5: 0xC685 and 0xC784, 0xCB5C, 0xC031. All read pairs of a mask and an ink byte.

## Patch plan (STANDARD 4-5)
- Routine 0x6E90: rectangle filler. Evidence: 0x6E95 LD (HL),A
- Routine 0xA8BB: figure plotter. Evidence: 0xA960 LD (HL),A
- Routine 0xB1EF: figure plotter. Evidence: 0xB220 LD (HL),A
- Render model: the drawer's hook adds a picture to a list, in the game's own order; the list becomes sprites between the two halves of the copy of the
  buffer it belongs to. The buffer keeps the scenery without figures. Nothing in the game reads figure dots from it.
- Design: 4-bit hardware sprites, up to 66 at once, patterns in a cache of 128; a cut figure (doorway, screen side, top, portrait) gets cut patterns.
- Where the hooks live: the game writes port 0x7FFD in every pass (0x7395, 0x738B, for its sound), which puts the ROM back into MMU slots 0 and 1. All
  code is therefore in alternate ROM image 1 (0x2000 on), the ROM in force at that moment. A page of variables (slot 2) and the patterns (slot 3) are
  mapped only while a hook runs, with interrupts off; an interrupt that falls due meanwhile is taken at the hook's exit.
- Each part is patched at 0x75DD, whichever way it came; part 1 stands loaded in the start state and is patched in the build. Its tape blocks come from the player's tape held in Next memory.
- The sprites stand inside the window of NextReg 0x19 (0x15 = 1: over the border the window would not cut): the view of part 1 has 14 rows, of part 4 16, of the others 18.
- Clears without the drawers: the filler 0x6E90 with the view's address (0x5822 or 0x5820) and 28 columns or more takes the sprites off; so does 0x75DD, and in part 1 0xA406, where its end blots the view
  out dot by dot without the filler.
- Scene fades: a part's fade routine calls the same filler eight times, five frames apart (bright cyan, cyan, bright red, red, bright blue, blue, black; EXX / DJNZ after the call).
  The figure dots stay in the original's picture while the paper changes, so the sprites stay too and take each step's ink and paper from the second sprite palette;
  the black step takes them off, and the next list shows the first palette again. The fade behind the last scene fills the whole screen from its first cell
  (24 rows), not the view. A new scene's own colour fill (not from a fade routine) takes the sprites off as before. Painted figures fade as their dots' two colours.
- Figure plotters: none: the drawers (0xA8BB-0xAA57, part 1's men and things, 0xB1EF-0xB23E, part 1's bullets, 0xC84B-0xC961, part 2, 0xC499-0xC671, part 3, 0xC88C-0xCB71, part 4, 0xC685-0xC871, part 5) write into the parts' view buffer at 0x8000, never to the screen; the copy of the finished view brings it there
- Drawn over figures: 0xB186-0xB236: part 2's portrait, drawn after the figures; the build cuts the sprites where it stands
- New feature: Figures in their own colours in all five parts
- SD save: not added: the game saves nothing; the save calls at 0xF130 and 0xF141 (bank 0) are a rest of a tool: no byte pair of the 128K points at 0xF125-0xF12F, its file name at 0xCD03 holds picture data, and the recording never runs it (63,359 frames)
- New feature: Parts 4 and 5 start with no wait for the tape
- Later parts: served: parts 4 and 5, and 2 and 3 after a new game, stand in Next memory from the player's own tape and answer the game's loader (0x8200, called at 0x7623 for a block's name and at 0x7653 for the block); the recording plays through all five
- New feature: Light ring round figures (option to switch off)
- Player figure: frame 1500, 120,32-143,63: record 0xAA6F, the first of six: 0xAA70 line, 0xAA71 column in dots, picture at 0xAA73
- Player colour: dark white: with a warm tint, soft cream (RGB 6,6,5), as the look settled for this game has it; the original gives the agents no colour of their own (black ink on the view's cyan)
- Colours kept: #482400, #484848, #DA9148: owner 2026-12-31, "only muted / pastel single colours are acceptable for monochrome / low colour games to help differntiate the sprites"
- Why that rule fits here: the original draws every figure in black ink on the view's one colour; a kind has one muted colour, and a dark shade of it for his black dots.
- Figure colours: by type: agents soft cream with dark grey for their black dots, gangsters soft tan with dark brown, flashes pale; things (bullets, crates, barrels, bottles, every car, the evidence, the arrow, the gun sight of parts 3 and 5) black
  on cyan as in the original in every part; the white star on a gangster is his gun's flash, not the sight; dark dots inside a body are a dark shade of its colour. One fixed colour a kind, never read from the screen.
- Figure outline: mask: the artist's own ring of light dots at the edge of a figure stays, in the scenery's cyan with a palette entry of its own; no
  second outline is added. NXC option `No figure outlines` leaves the ring out
- Design asks: outlines, colour differs
- See-through effect: no: every picture has a mask; a dot the mask closes is solid, and gaps between legs stay open (0xC4A2 on reads mask, then ink)
- Clean scenery: possible: with every figure dot put back to background for 6,000 frames of parts 2 to 4 and 2,600 of part 5 no byte of memory
  outside the buffer and the screen differed
- Blitter evaluation: not used: new patterns are few (1 to 4 a pass on average, 34 at worst, 128 bytes each) and go up by OTIR at 28 MHz inside the time the
  original's drawer took
- Default 1: met: every figure, bullet, flash and crate of the five parts is a sprite
- Default 2: met: scenery, panel and texts stay on the game's own screen
- Default 3: met: sprites follow the game's order of drawing; the later one is in front
- Default 4: met: fixed colours by kind, the look settled for this game
- Default 5: met: a figure shows for the passes the original shows it, with the buffer it belongs to
- Pace: a hook waits on the beam until the time the original's drawer takes has passed. That time is a formula of lines, columns and steps, exact for
  all 64,019 draws of the recording (sixteen drawers; the seventeenth, part 5's bullets, is not reached in it); what a hook runs over is taken off the next ones. Part 1 waits for a
  frame at its loop's head (0xA266 HALT) and ends close before one, so its men leave 700 T over, and 800 for each bullet drawn behind them.
- Chosen: patch.clean-scenery. Rejected: hooks in a page at slot 1 (0x7FFD writes throw it out), a fixed wait a pass (parts 2 and 3 differ by a factor of ten).
- Joystick: none
- Pace start: 130-142:1; 480-500:1; 560-580:1
- Pace keys: P,O,Q,A,SPACE
- Pace pass: 0xA2AC
- Look moment 1: frame 881 beside the original: the agent on the crates by the sign, grey with a pale face, solid; scenery and panel as the original.
- Look moment 2: frame 1181: the agent and three gangsters in tan and brown on the crates, each solid with the artist's light edge; the men stand elsewhere than in the original (the runs part).
- Look moment 3: frame 1481: the agent on the top crates, a gangster kneeling below, two men one over the other at the right, the nearer in front.
- Look moment 4: frame 1781: two gangsters over the agent's legs, one cut by the frame at the right; a bullet left of the wall with its light edge (the picture at 0xB28F has it).
- Pace loop: 0xA266: 1.0000 worked out over the recording: 3956 waits, 494 with hook work, 0 end a frame late, part 1
- Pace loop: 0xA7C9: 1.0000 worked out over the recording: 304 waits, 2 with hook work, 0 end a frame late (few waits: over the whole loop), part 1
- Pace loop: 0xAE66: 1.0000 worked out over the recording: 2926 waits, 639 with hook work, 0 end a frame late, part 2
- Pace loop: 0xAC25: 1.0000 worked out over the recording: 1169 waits, 129 with hook work, 0 end a frame late, part 3
- Pace loop: 0xB113: 1.0000 worked out over the recording: 6764 waits, 496 with hook work, 0 end a frame late, part 3
- Pace loop: 0xB5FA: 1.0001 worked out over the recording: 6911 waits, 323 with hook work, 0 end a frame late, part 4
- Pace loop: 0xB13A: 1.0000 worked out over the recording: 469 waits, 35 with hook work, 0 end a frame late, part 5
- Pace loop: 0xB254: 1.0000 worked out over the recording: 3934 waits, 1 with hook work, 0 end a frame late (few waits: over the whole loop), part 5
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 1 of 11 figure(s), never read at any moment (first frame 1181 (build frame 1188) at (169, 85)); h not judged: the gaps of 7 of 9 figure(s), never told from the scenery in the sprite's place and pose (first frame 881 (build frame 880) at (235, 91)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Exits
IX, IY, the other register set (but A and F of it behind part 1's men), SP, I and R are the original's at every exit; so are IFF and, at 0xC7B6, the flags (its caller reads them). The rest is left as
it falls. The instruction that writes each before anything reads it (found by running the original with one register turned over at the exit):
- 0xA984 (part 1): A 0xA8C1 or 0xB1B4, F 0xA98D, BC 0xA987, DE 0xA988, HL 0xA8D1 or 0xA834; the other set's A and F 0xB5B8 (the copy's POP AF, before anything reads them).
- 0xB236 (part 1): A 0xB1F9, F 0xB1FC, B 0xA65A, C 0xB123, DE 0xA6B3, HL 0xAB1C.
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
- 0xA948 (LD SP) has the picture in HL, the buffer in DE and the record in IX; lines at 0xA94C, lines cut off above already taken off HL. 0xB219 (LD SP) the same for a bullet (picture 0xB28F).
- Shown between the halves of its copy: 0xA2AC. View: 28 columns, 14 rows.
- When a man falls or stops, his picture changes a pass before his size (32 to 35 lines), and the original shows three lines of the next picture under his
  feet for that pass; the build leaves them out (4 times in the first 2,600 frames).
- Mirrored at the buffer's right side the original's step from third to third comes a row early and puts a column of the man 64 lines too low; the build does not.
- Pictures 0xD494, 0xD594, 0xDE94, 0xDF94, 0xE414 and 0xE514 stand in the game's own list (0xAB9B) and never appear in the recording; they are in the build as gangsters. 0xE614 is the player shot
  (record 0 in a run without keys; nobody dies in part 1 of the recording): he keeps his own colours.

## Results
- 2026-12-30, quick verify: 2,000 frames of the recording (part 1) and every part played alone (700 frames each, five keys in turn): no register, byte or dot
  differs. 3,095 unit cases over all 17 drawers: every picture by every drawer of its kind, at each side, cut at each column, at top and bottom, upside down,
  both ways, under the portrait, with the interrupt falling inside the hook. 12 of 12 planted faults caught. Each part
  played without keys to its end or for 6,500 frames: no figure left on a wipe or a text.
- JNext, frames a pass against the plain build: standing still, part 1 3.450 / 3.500, part 2 4.760 / 4.720, part 3 5.000 / 5.000, part 4 4.023 / 4.033, part 5 4.000 / 4.000.
  With keys: part 1 3.924 / 3.886, part 2 4.713 / 4.455, parts 3 to 5 1.00. The plays of part 2 part at pass 58 (random numbers); the 55 passes before that take the same time to 228 T.
- The start-up makes the pictures of the five parts in 2.1 seconds from the tape's bytes; the NXC carries none.

- 2026-12-31: the whole verify found the figures (the car) left in full colour over the fade behind the last scene (frames 62112 to 62147); repaired as under Scene fades,
  at every scene's fade. Picture by picture over frames 62098 to 62144 the car now fades with the scene. 3 new planted faults.
- Loop pace over the whole recording (the lines under Pace pass): 1.0000 in every part's waiting loop that does hook work, so the 45 frames more that part 2 took in 1,230 on an emulator
  come from the plays parting at pass 58, not from the hooks. Part 1's two lines are from a run over the start state's own waits; parts 2 to 5 from a second run with their
  HALTs named (an address that is a wait in one part is plain code in another, so that run's counts are of passes by the address).

## Hardware checklist
1. Part 1: the player in dark grey and cream, gangsters brown and tan; at the view's sides they go behind the frame. Part 2: the portrait covers the men when he leans out.
2. Part 3: men cut off cleanly at doorways and windows; no sprite left when the text comes.
3. Part 4 starts with no tape; the view scrolls and figures stay with the stairs. The stand-off at its end shows both men.
4. Part 5: the fall at the end. Then a new game: part 2 comes again.

## Lessons
- [kb lesson.7ffd-write-maps-rom-over-slot-1: the sound call of every pass] failed: hooks planned in a page at slot 1 would have been thrown out by the sound call of every pass; the alternate ROM image holds.
- [kb lesson.drawer-time-as-a-formula: fourteen drawers of four parts] worked: lines, columns and steps between characters give a drawer's T with no error, so each hook can pay it back itself.
- [kb lesson.displaced-loop-entries: an unlisted man given back to the game] failed at first: three drawers jump back into their own first bytes, so the patched jump must be taken out while they run.
- [kb lesson.sprite-window-over-border: parts 1 and 4 in an emulator] failed at first: with sprites allowed over the border the clip window does nothing, and the model had applied it all the same; the first emulator pictures showed men on the frame.
- [local: the fade behind the last scene, frame 62112 of the recording] failed at first: short runs never reach it; it fills the whole screen, not the view's address, and figures that are not in the screen's dots must fade with it, not vanish.
- [local: the portrait's side in part 2 is a variable the game moves on after drawing] failed in the checker: the game moves its variable after drawing; the place must be read when the portrait is drawn.

## Friction
- reuse: [local: tape_place, startpics (with one new step, pairs), hlib_late and the unit case scaffolding were taken as they are]
- retries: [local: the start-up pictures went from over 5 to 2.65 seconds, and with a step of their own for mask and ink pairs to 2.1 with part 1 in; cost 5 runs]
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
- 2026-12-31 B1: the sprites fade with their scene.
- 2026-12-30 B1: part 1 converted, part 4's window, first emulator pictures and speeds of all parts, the start-up maker's step for pairs.
- 2026-12-31 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
