# Draconus (48K, flip-screen adventure; pictures made at start-up)

Techniques: none (no card applied: the game's screen stays its own, sprites stand where its drawer would have drawn).

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Every figure a solid sprite made at start-up; under 1.00 in speed (0.976), to be given back at the next update.

## Snapshot and start (0b)
- 48K; IM 2 (I = 0xFE, vector 0xFDFD, routine 0xFF1B counts at 0xED56). Start file: the state at the end of the program's tape (every byte the hooks replace is there, and the free ranges are as in the recording's start; 1,631 bytes differ from the recording's start: screen, back buffer, variables).
- Both builds carry Sinclair's 48K ROM as their alternate ROM: the noise routine 0xD9DA reads ROM 0x0101-0x0B32. The hooks' entries lie in its free bytes from 0x386E.
- The tail stands at 0xBFA6-0xBFFF (never read or written over the recording; 90 bytes).
- Start keys: SPACE at the title; the default keys walk with Z and X.

## Patch plan
- Routine 0xC295: figure plotter. Evidence: 0xC316 LD (DE),A
- Routine 0xD05A: screen copier. Evidence: 0xD06F LDI
- Render model: figures are ORed (mask table 0x6500) into a back buffer 0x6600 (30 x 176), the buffer is copied to the screen and what each figure covered is put back.
- Chosen: none: own design: the drawer runs as it did but for its store at 0xC316 (NOP): the buffer holds no figure; sprites show what was noted, behind the copy. Rejected: leaving the drawer out (every register it leaves would have to be made again).
- Design: design/design.json and design/model.py. Changed from it: the drawer is not skipped (one store left out), entries in the ROM's free bytes and not in game memory, the boss's neck in the boss's red.
- Readers: 0xC310 reads the buffer byte and 0xC311 saves it for the put-back: the buffer holds no figure there, so the put-back writes the same bytes again. Checked at every draw of the recording: registers as the original's, buffer unchanged.
- Figure plotters: none: 0xC295 draws every figure into the buffer 0x6600, which 0xD05A copies to the screen
- Drawn over figures: 0xD5AE-0xD60F: scenery animations written into the buffer after the figures; the sprite stays in front (known limit, 29 dots in 15 of 11,686 passes).
- Pictures: 131, made at start-up from the game's own bytes (0.92 s); 419 patterns, loaded into the sprites' memory in halves of 64 as shown.
- Depth: the later drawn in front, as the game.
- Default 1: met: every figure the drawer gets is a sprite
- Default 2: met: rooms, texts and panel stay the game's own screen
- Default 3: met: the game's order of drawing
- Default 4: met: one calm colour a kind, black outline
- Default 5: met: a figure shows while the game's picture of it stood; off at every clear of the view or the screen
- Design asks: outlines
- See-through effect: no: the mask at 0xC312 clears only the dots beside the ink, the room shows through open gaps as here
- Clean scenery: not: the game composes its own buffer and it is kept
- Open call 51576 -> 52775 (0xC978 -> 0xCE27): the copy of the back buffer to the screen, from a screen the recording and the search never show (0xC96D, reached by 0xC91D JP Z). Disposition: entry: `0xC978 CALL 0xCE27` lands on the jump table's `0xCE27 JP 0xD05A`, whose operand is the hook's (local.copy.jp): the same hook as at every other copy, nothing noted means no sprites.
- Open call 51585 -> 52793 (0xC981 -> 0xCE39): a writer of colours only (36,300 attribute bytes, no dot, in the survey), on that same screen. Disposition: fallback: original look drawn, no figure is drawn by it and no hook stands in it.
- Player figure: not told: read from the game's own place bytes 0x63BC
- Figure outline: shape: 1 pixel up, down, left, right in black; option No figure outlines; none on fading dot pictures
- Player colour: game ink 4, bright 1: the original shows him green in all of the recording (the rooms' empty cells are green), and its panel's picture of him is bright green; bright, to stand out from the darker green walls.
- Figure colours: by type: player bright green; lizard, molecule magenta; bubble, bird, diamond cyan; spider, claw red; flame bright red; explosion bright yellow; boss neck red; skull, fish, dart white; sparkle, ring bright white.
- Roles: body 1, inside 2, outline 3; entries 4-15 of each sixteen are free for painting.
- Blitter evaluation: not used: a pass loads at most 22 patterns (2,816 bytes), under 5 % of the 3 frames of a pass at 28 MHz
- New feature: Solid figures in one colour each
- New feature: Thin figure outlines (option: No figure outlines)
- Joystick: the game's own menu offers Kempston.
- Look moment 1: the same room: the kneeling player with his fist out at the same place, green in the original, bright green here; the three bubbles at the same places, green (white and green at the left wall) in the original, one cyan here.
- Look moment 2: the same room: the player falling, bright green and whole; the bubbles a few steps apart from the original's, cyan; rocks, walls and panel the same.
- Look moment 3: not the same scene: the original shows GAME OVER with its stars, the build is in the next game already: the player in front of a cyan bubble, three lives.
- Look moment 4: the same room in both, a new game: the original's player drops in at the top, the build's kneels at the bottom; bubbles cyan, a green rock seen through one as in the original.
- Pace start: 100-110:SPACE
- Pace keys: Z, X
- Pace pass: 0xF023
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Divergence advisory: 2026-12-29 81 unknown of 153 divergence(s); first: divergence at pass 8, frame 250 not proven timing or fault: the game at 0xC310 read 0x70DB: build 00, original 78 (last written by game code at 0xC369: the chain goes back further) (after an interrupt was taken inside a hook call (hook 0xCE27): the original gets it as many T after the site, at most 
- Look: agent-judged 2026-12-29, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: holes in 1 figure(s) the original never shows in the same place and pose (frame 711 (build frame 717): 6 open pixel(s) at (130, 123)); h not judged: the gaps of 1 of 3 figure(s), never told from the scenery in the sprite's place and pose (first frame 711 (build frame 717) at (127, 120)); 4 moments, pace 0.97 (simulator; emulator 0.9724); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-29, B2 passed on the agent-judged look (4 moments, pace 0.97 (simulator; emulator 0.9724); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- 1,500 frames: 401 copies, 1,735 draws, sprites as the original's figures (552,846 dots); unit cases 1,479 with 1,082 interrupts inside hooks; 13 planted faults.
- 131 figures, margin round all, 6 fading-dot pictures without outline. Sheet: 16 kinds on their rooms, original beside build, looked at.
- Carried bytes of the game (nexclash.derived): pictures 0; 693 bytes of 49,383 flagged as runs that also stand in the game (hook page and start-up bank tables).
- OverSpec: plays (walking, a room change, a death).

## Pacing measurement
- JNext, the sprite build beside the plain one: 0.9757, worst third 0.9651 (410 updates, 1,341 frames). The hooks add about 7,700 T of 3.5 MHz time a pass of 3 frames or more.
- Speed revisit: 2026-12-29, pace 0.9706 (simulator; emulator 0.9724) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open

## Dependency investigation
- The buffer is read by the put-back alone (0xC310 saves what the put-back writes); the noise routine 0xD9DA reads the ROM.

## Lessons
- [local: at the rebuild of every game with start-up pictures; cost 1 look; the option's file had other bytes than its record] process: when the shared maker of start-up pictures changes, rebuild every game that uses it, options too, before the merge: a sample had left this one out.
- [local: at mkrecord; cost 2 rebuilds; outline-less pictures] failed: pieces cut round the dots alone left no 1-dot margin; cut them round the dilated picture.
- [local: at the first build; cost 1 toolkit change; pictures in the printer buffer] worked: the loader stub puts the printer buffer back before the start-up picture maker too (startpics.Recipe(printer=True)); without it the maker reads what the loader left there.
- [local: at the hooks; cost 0 runs; a drawer whose save and put-back the game keeps] worked: leaving out only the drawer's store keeps every register and the put-back right.
- [local: at the interrupt cases; cost 2 runs; IM 2 game] worked: I points at a table in the hook page while it is mapped; an interrupt goes through hlib_r_isr, and a case that takes one at every 7th instruction proves registers, memory and the count.

## Friction
- reuse: [local: chuckie_egg_2's entry, recipe and verifier scheme] taken over.
- retries: [local: at the first build; cost 4 rebuilds; R constants and the interrupt's fetches]
- environment: [none: nothing of the machine or the tools stood in the way]
- hand-rolled: [local: at the verify; cost not measured; the drawer and interrupt cases]
- scratch: [none: scratch scripts dropped]

## Technique use
- [none: no card applied]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-29 design checked; engine built, 1,500 frames identical, unit cases and planted faults.
- 2026-12-29 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
- 2026-12-30 the no-outline option builds to other bytes: its pictures are now made at the start like the default's. Game and pictures are the same after the start-up; the record holds the new MD5.
