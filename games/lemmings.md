# Lemmings (128K, sixty levels in memory, up to twenty lemmings at once)

Techniques: patch.display-atomic-switch

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Looked at in JNext and OverSpec.
The option "Mouse" (off by default, the 1.0 builds unchanged) is made and waits for a release: "Mouse option" below. The number 1.1 is kept for
the planned change that accepts more dumps.

## Snapshot and start (0b)
- 128K, port 0x7FFD with ROM 1, IM 2 (I = 0x80, handler 0x7F7F, which calls 0xCA90 in bank 0). The start file is made where the game's tape finishes loading: the card of level 1, keyboard chosen (the game's default). All 60 levels are in memory; nothing loads in play.
- The recording runs the same code (2,851 addresses it runs hold the same bytes), played with a Kempston mouse on level 2, 2,559 frames. Its own start state is level 2 in play.
- Both builds carry the 128K's own two ROMs: the game calls PIXEL-ADD (0x22B0) of the 48K ROM, which the Next's own ROM does not hold there.
- Start-up tail 0x5B16; 0x5B00-0x5BFF kept.
- SPACE leaves the card; SPACE in play is the pause.

## Suitability and coverage (stage 0)
- Moving figures: likely (up to twenty lemmings drawn anew each pass).
- Machine-played calls: 0 (the recording is a person's play)
- Decision: suitable

## Patch plan (STANDARD 4-5)
- Routine 0x8387: figure plotter. Evidence: 0x83FF LD (BC),A
- Routine 0x8549: figure plotter. Evidence: 0x854D LD (HL),A
- Render model: two screens (banks 5 and 7). A pass (0x9644) copies 30 columns by 128 lines of the level bitmap (0x5C3D) to the hidden one, runs the lemmings, draws every record (0xA20E, CALL 0x810A at 0xA23D), waits in HALT; the interrupt draws the cursor and flips (0xCAB1, CALL 0x8104). One flip a pass, never inside the draw loop.
- Records: 0x8C3D, 20 bytes; 0 to 5 are doors, then the level's water and flames, then the lemmings. Never more than 20 lemmings on any of the 60 levels.
- Figure plotters: 0x8387-0x84EB, 0x8525-0x8531
- Design: a lemming's draw is left out. r_draw sends his one or two patterns and places to the sprite set not on show (2 x 40 sprites and patterns), hidden; r_flip hides the old set and shows the new one right after the game's own flip. The number over a bomber (CALL 0x810D at 0xA98C) is a sprite of its own; the cursor sprite covers the one the game draws.
- Port 0x7FFD: main loop and interrupt write it, which puts slots 0, 1, 6 and 7 back. r_draw and r_num run with interrupts on: code and variables at 0x7D80-0x7EF5 (slot 3, never put back). r_draw maps its table and patterns in slots 6 and 7 and starts again when the table's mark is gone. r_flip runs in the interrupt (interrupts off), its worker in slot 6; the variables it reads stand in slot 7. No DI anywhere.
- Left to the game: doors, water, flames, traps, bricks, holes, craters and the blast of a bomber (0xA2CB on): ground or a short burst in the level's ink. While a level fades (0xF575 is not 0xFF) the game draws its lemmings again, so they fade as before; the sprites go off in the same flip. On a card, a menu or a result page no draw loop runs: no sprite.
- Pause: no flip comes (seen in a driven run, frames 500 to 800), so sprites and screen both stand still.
- Drawn over figures: 0x8525-0x8531: the cursor and the numbers; both are sprites in front of the lemmings
- Player figure: frame 900, 171,47-178,54: the cursor's cross: x 0xF56A + 8 = 171, line 0xF56B = 47, 8 x 8 dots
- Player colour: game ink 6, bright 1: the level's one ink (0x5B77) for lemmings and ground alike; the build gives them clothes instead
- Figure colours: hair green, face, hands and feet skin, clothes pale blue (one blue for all levels), umbrella tan, handle, pick and chips grey, number and cursor light grey. The game has none of its own: lemmings are in the ground's ink.
- Clothes: four blues were laid side by side on every ground; RGB333 4,6,7 is the one that reads on the two bright blue levels and is still blue on black.
- Number: as a sprite in light grey; in the ground's ink it runs into the ceiling and the lemming.
- Figure outline: shape: one dot up, down, left and right in the paper of the level (0x5B77, black on 58 levels, blue on 2). It cuts the lemming free from ground of the same brightness and does not show on open ground. NXC option `No figure outlines`.
- Game mask: cross: picture 0xCA25, mask 0xCA1D, 8x8, rows, clear, bank 0: 0xCA00 CALL 0x8110 cuts the mask out of the screen (0x8576 AND (HL)), 0xCA08 CALL 0x810D puts the cross into the hole (0x854C OR (HL)): its ring and corner dots are the game's
- Game mask: box: picture 0xCA2D, mask 0xCA35, 8x8, rows, clear, bank 0: the same two calls at 0xCA11 and 0xCA19
- Later parts: held: the tape's BASIC loads all its blocks before it starts the game: "LEMCODE1" (2,048 bytes to 0x4000) is the last but one of them, moved from the screen before play. All 60 levels are in the start file; nothing loads in play
- Colours kept: #48B648, #91DAFF, #DAB691: owner 2026-12-29, "RE wwf, tan and pale blue are good enough - we determined in other games that these variations of colours can add a lot to games"
- Gaps: every gap between arm, leg, pick and body is open; no picture has a filled place.
- Design asks: effects, see-through, outlines, colour none
- See-through effect: no: the plotter ORs, so scenery showed through a lemming; no rule of the game uses it
- Clean scenery: possible: only the plotter reads the hidden screen (its own OR); steps, holes and hits use the level bitmap at 0x5C3D
- Blitter evaluation: not used: 128 bytes a pattern with OTIR at 28 MHz inside the time of the draw left out, about 1,000 T of 2,630 to 3,830
- New feature: Lemmings in colour: green hair, blue clothes, umbrellas
- New feature: Thin outline round figures (option to switch off)
- New feature: The cursor and the bombers' numbers in light grey
- Player keys: mouse: left gives the job and leaves cards, right follows, middle lets go, wheel towards you next job, away the one before
- Player keys: switch: tick Mouse on the patch's menu, and Q, A, O, P and M then do nothing
- Player keys: start: SPACE leaves the first card and pauses, 3 to 0 pick a job, X next, Z previous, 1 slower, 2 faster release
- Default 1: not covered: only by the sites table's count: 0x8387 is entered by the JP at 0x810A alone. Two places call that: the draw loop (0xA23D), which is the patched site, and the blast of a bomber (0xA303), left to the game; every lemming, number and cursor is a sprite
- Default 2: met: ground, doors, water, panel and text stay on the game's screen
- Default 3: met: a later record in front, numbers before lemmings, the cursor before all
- Default 4: met: one fixed colour a part, outline in the ground's paper, never read from cells
- Default 5: met: a lemming shows in the passes the game draws him in, no longer
- Chosen: patch.display-atomic-switch (two sprite sets, changed at the game's own flip). Rejected: patch.xor-overlay-keep-ula (the screen is copied whole each pass, nothing is XORed)
- R: not kept: the game holds no LD A,R (searched in the banks its code runs from; the verify stops if one appears).
- Register left changed at 0xA240 (A, F, BC, DE, HL, AF'): the original's drawer leaves its own work values; BC is popped at 0xA240, DE loaded at 0xA241, A at 0xA21D, HL at 0xA22A. At 0xA98F: A is loaded at 0x9929. tools/deadcheck.py: PASS.
- Joystick: none
- Controls: Q up, A down, O left, P right, M gives the job, X and Z next and previous job, 3 to 0 pick a job, 1 and 2 slow and quicken the release (seen in OverSpec, 2027-01-02), SPACE pause. The game also reads a Kempston mouse, chosen before the game starts, in the tape's own loader: the start file is past that choice and has the keyboard, and no code of the game changes it later. The option "Mouse" chooses it.
- Mouse: switch 88B9:00>01,7C92:FE>3E,7C93:00>01,7C94:30>32,7C95:02>8C,7C96:2E>F5; wheel up AF66 call AFEE; wheel down AF66 call AFC5; org 8708; ram 88A0: the game's own Kempston mouse reader; 0x88B9 is the loader's choice, and the other five bytes set the second flag the buttons need; the wheel calls its previous and next job ("Mouse option" below)
- Pace: a draw takes 680 + 97.5 T a byte in the original (2,630 T for 20 bytes, 3,784 T for 32); each picture's table entry holds the wait that is left after the hook. A pass takes about 1,600 T more elsewhere (flip 480, the look at each door's and flame's draw 180); each lemming gives 300 T of it back, so the build is a little slower than the original with one to four lemmings (under 1 percent of a pass) and up to 3 percent faster with twenty, before the HALT rounds it to frames.
- Pace start: 600-606:SPACE
- Pace keys: O,P
- Pace pass: 0x9644
- Pace loop: 0x965E: 0.9976 worked out over the recording: 776 waits, 776 with hook work, 5 end a frame late
- Pace loop: 0x8253: 1.0000 worked out over the recording: 1 wait with hook work, none late
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-30, pace 0.9973 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 749, (170, 48): look there); h not judged: the gaps of 7 of 9 figure(s), never told from the scenery in the sprite's place and pose (first frame 1507 (build frame 1501) at (166, 54)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Mouse option
Off by default. The option is the game's own mouse play, as its tape loader's choice gives it; one hook adds the wheel.
- 0x88B9 (bank 2) is read by the cursor (0x7C6D), the scroll at the edges (0x7D0E) and the right button (0x7D3B). The left button, the keys and the
  cards test a second flag, 0xF58C in bank 0 (0xC7A7, 0xC7CF, 0xC82B, 0xC891, 0xC8EF, 0xC98C, 0x8FD1, 0x92B7). Only 0x8F17 copies the first to the
  second, once, right after the tape: the start file is past it. With 0x88B9 alone the cursor moves and the left button does nothing.
- The start file has another bank at 0xC000, so the option cannot set 0xF58C itself. Instead the reader does, at each read: 0x7C92 CP 0 / JR NC,+2 /
  LD L,0 (a carry that never comes, so the JR is always taken) becomes LD A,1 / LD (0xF58C),A / NOP. A and the flags are dead there: 0x7C98 is LD A,L. Nothing jumps
  into 0x7C93-0x7C97 (searched in all banks). 24 T for 19 T, once a frame, in the interrupt, mouse only.
- So the first card, drawn before the first read, still waits for SPACE, as it says; every later card says PRESS FIRE and waits for the left button.
- Left: the job, at the lemming under the cursor. Right: the cursor stays with that lemming; middle: lets him go. 3 to 0, X and Z pick a job (the
  cursor does not reach the icons), 1 and 2 change the release rate, SPACE pauses. Q, A, O, P and M do nothing while the option is on.
- At the first level the cursor may start in another place: the game takes its first count against 0xFF.
- Results, 2027-01-02. The three 1.0 builds keep their MD5s; the option adds lemmings_mouse_sprites.nex ffd6bf2ad601e8fcadee49381ee1a34b, 159 bytes from
  the main build (the Mouse line). With `No figure outlines` too: da14f1b33210794858459a352f033dab, both options' bytes, none shared.
- Simulator (`python -m nexclash.mouse trial`, start 50-56:SPACE, split 300, x=7D02, y=7D03): still, four ways, ports read: all pass. Level 1 let run
  out: the result page and the next two cards wait for the left button and not for SPACE. 0x88B9 alone: a lemming under the cursor gets no job.
- OverSpec and MAME 0.289, both mouse builds: one notch is one job, ten each way through both ends of the panel; several notches at once are all taken; a notch in the pause
  waits for its end; the cursor goes the mouse's distance (past 0 and 232 the view scrolls); right follows a lemming, middle lets go, left gives the job the
  wheel chose. In OverSpec also level 1 let run out, P and O choose level 7, and the wheel works there; and a start from NextZXOS.
- The middle button is read once a pass: in MAME a press of 5 frames was missed once, 12 frames was not. That is the game's own reader, the same without the wheel.
- MAME 0.289 stopped in some of these runs, in its own sound code (audio_resampler_lofi); the same build and input ran through at other times.
- Pace, mouse not touched, game passes counted in JNext 1.3.0 against the released build: level 1, 4,800 frames, 1,539 for 1,544 (0.997; five or six lost in the first
  seconds, then the same 133 in every 400 frames); level 9, 302 for 303; level 20, 1,080 for 1,085 (0.995). So not frame for frame: in OverSpec the lemmings are 3 to 5 dots behind from there on, and no more.
- The wheel: the keys are branched on where they are read, once a pass (0xAF11, called from 0x9647, bank 0 at 0xC000), and leave no input byte, so a notch calls
  the routine that X or Z reaches over 0x7D56 and 0x7D51: 0xAFC5 next, 0xAFEE previous. The site is 0xAF66 LD BC,0xFEFE, after the pause key. Both routines were called
  with each of the eight jobs and random IX, IY and second registers: one job on, the last to the first, those registers kept, neither runs 0xAF66, both end with
  bank 0 in. Towards the player = next = one icon to the right, as the panel runs.
- Free RAM for it, 0x8708-0x88B7: filled with a pattern it stays whole, and the rest of the RAM is equal to a run without the pattern, in each of the 60 levels (1,500 frames: card,
  every key, scrolls, pause, buttons) and in 30,000 frames each of levels 1, 4, 9, 19, 29, 44, 58 and 60 with their result pages and cards. 0x8415-0x84D8 and 0x85AC-0x86FF look free and are written.
- No button for the pause: the game itself uses all three. The pause key is bit 0 of A after the reads at 0xAF5F, 0xB0DD, 0xB0EE and 0xB0F7.
- Not tested: a real mouse, a board.

## Load and save blocks
- None: nothing is loaded or saved in play.

## Painting
- Keys JOB:number:line,byte. Entries: 1 clothes, 2 hair, 3 outline, 4 skin, 5 umbrella, 6 handle and tools, 7 number, 8 its ring, 9 cursor, 10 its edge; 11 to 15 free. While v_line is 1 the hook writes the level's paper into 3, 8 and 10 and no other.
- The parts of a picture are rectangles in docs/profiles/lemmings.json; the dots come from the player's copy.

## Results
- 2026-12-30, simulator: the recording's 2,559 frames and six driven runs (levels 1, 3, 4, 7, 9, 20, every job given through the game's own code): 14,900 draws, 574 numbers, 4,469 flips, identical; at most 20 lemmings at once. Levels 1 to 20, 1,500 frames each, every third pass looked at: 15,040 draws, identical.
- 1,903 unit cases: all 298 pictures at the edges, twenty lemmings of two sprites with twenty numbers, an interrupt after each of 670 steps of a draw, every paper, the fade, every speed. 9 of 9 planted faults caught.
- The visible-colour count: method: the screen bytes under each draw; still holding a figure's dots 0.
- Not proven here: emulators, a board, the pace of a whole pass.

## Hardware checklist
1. Lemmings walk in colour in step with the view when it moves; none doubled or left behind.
2. A bomber's number stands over his head and goes with the blast.
3. The end of a level fades with no sprite left on the result page.
4. With the option "Mouse": the list under "Mouse option".

- Look moment 1: the first level under the trap door: three lemmings at the same places on both sides, magenta in the original, blue coat, green hair and light skin in the build; rock, lamp, cursor, clock and icon bar alike.
- Look moment 2: scrolled to the empty right side: rock and black on both sides, no lemming stands in the empty part and none is left over from the view before; the cursor is white in the build.
- Look moment 3: scrolled back with eight lemmings out: they walk the cave floor on both sides, a few dots further on in the build, each whole and in the same three colours; no coloured square on the rock.
- Look moment 4: the middle of the level with the exit: ten lemmings out on both sides, at the left edge one is cut off as the view cuts it; the clock differs by one second.

## Lessons
- [kb lesson.paged-slots-under-7ffd-interrupt: r_draw] worked: a hook with interrupts on may use slots 6 and 7 when a mark in its page tells it to start again; only hidden sprites are written meanwhile.
- [local: at the first verify; cost 1 run; the flip's worker in slot 7] failed: the page hid the game's own variables at 0xF5xx, so no sprite showed; found by the first verify, cured by slot 6. Before a page is chosen, list the game variables the hook reads.
- [local: at the first build; cost 1 run; the picture recipe's canvas was too wide] failed: the start-up maker ran past its step limit; the canvas is now each picture's own size.
- [local: at the picture sheets; cost 2 rounds of sheets; the design's colours by rows] failed: they coloured arms, picks and fists as hair and filled gaps; each picture was looked at enlarged and 15 were corrected by hand.
- [local: the Mouse option, 2027-01-02; cost 1 round] failed: one flag was taken for the whole mouse: the trial that only moved the cursor passed, and the left button did nothing. A second flag, copied once before the start file, drives the buttons. Every button's effect in play is watched now, not only the position.
- [local: the Mouse option, the wheel; cost 1 look] failed: a free RAM test read the notes line while the line was being changed, and "found" the new hooks as writes. A test that runs on gets its own copy of its input.
- [local: the Mouse option; the flag's bank is not at 0xC000 in the start file] worked: the bytes of a test that can never be true, in the game's own reader, hold the code that sets it.
- [local: at the hook design; cost not measured; patterns sent inside each draw's own time] worked: no upload is left for the flip.

## Friction
- reuse: [local: the scaffolding came from another 128K engine]
- retries: [local: at the first verify; cost 1 run; the worker's page hid the game's variables]
- environment: [none: the shared gate was short]
- hand-rolled: [local: at the verify; cost not measured; the recording gives few jobs, so runs that give every job were written]
- scratch: [local: picture sheets stay outside the repository]

## Technique use
- patch.display-atomic-switch: used: a second sprite set is filled hidden and shown at the game's own screen flip

## Lesson use
- [none: no approach taken from another game failed in this stage]

## Stage log
- 2026-12-30 B1: hooks, start-up pictures, verify, driven runs, unit cases, planted faults, painting, outline option.
- 2027-01-02 the option "Mouse": the game's own reader and its second flag; simulator and OverSpec; no recording in the reference files, so no replay.
- 2026-12-30 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
