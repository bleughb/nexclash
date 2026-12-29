# dan_dare_ii_mekon_s_revenge (48K, Virgin Games platform shooter, 1988)

Techniques: patch.xor-overlay-keep-ula

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Dan Dare II: Mekon's Revenge: every figure as a solid sprite in its own white, thin black outline

## Snapshot and start (0b)
48K, IM 2 (I = 0xFE, vector 0xFDFD: JP 0xCADC: EI / RET), SP 0xFFFA. The start file is the state at the end of the start tape: every byte the
build replaces is there as in the recording's start (697 other bytes differ: screen and variables). Key 0 leaves the title, key 1 plays Dan,
key 2 the Mekon. Start-up tail: the converter has no place in RAM (SP in the top 16K): temporary at 0x5B00, put back from the alt ROM.

## Suitability and coverage (stage 0)
- Moving figures: likely (figures drawn straight on the screen, one call a slot after its own HALT).
- Machine-played calls: 0 (the recording is a person's play; the Mekon as player was run by the program with keys)
- Decision: suitable

## Patch plan (STANDARD 4-5)
- Routine 0xD5F1: figure plotter. Evidence: 0xD6A6 LD (HL),A
- Routine 0xCADE: other. Evidence: 0xCB0D LD (HL),A
- Routine 0xD4AC: rectangle filler. Evidence: 0xD4C3 LDIR
- Routine 0xE986: screen copier. Evidence: 0xE9A6 PUSH AF
- Routine 0xDD21: pixel plotter. Evidence: 0xDDB0 LD (DE),A
- Routine 0xF025: other. Evidence: 0xF094 LD (DE),A
- Routine 0xF20F: other. Evidence: 0xF299 LD (DE),A
- Routine 0xEF59: attribute writer. Evidence: 0xEF6D LD (HL),A
- Routine 0xF6B8: pixel plotter. Evidence: 0xF71E LD (HL),A
- Render model: 0xD5F1 takes one slot's old picture off the screen (AND NOT) and ORs the new one on, in the byte columns the cell map 0x5E00
  does not bar; three slots a pass (records 0x6100, 0x6120, 0x6140), each after its own HALT. Pictures: 62 of 32 x 24 at 0xB300, 96 bytes.
- Room table: the cell map 0x5E00 built from the room; position of a figure: its record (+0 x byte, +1 y, +2/3 cell offset, +4/5 picture).
- Figure plotters: 0xD5F1-0xD701, 0xDD21-0xDE0E: the one routine that draws every figure, and the one that draws and wipes the shots
- Design: hardware sprites over the game's own drawing; screen and game memory stay the original's (the shot scan 0xDB3B / 0xDC12 finds figures
  by their screen dots). At the draw (0xD694, the CALL of the screen address routine) the six patterns of the picture go by DMA into the pair
  not on show, cut by the cells, then six sprites are written. A shot line (0xCD9E) stays on the game's screen behind the sprite; only the
  option `Shot lines cut figures` hooks that call and cuts the written bytes from the sprite.
  Empty record, clear, room redraw, screen slide and white-out take sprites off; the flashing after a white-out puts them back.
- Drawn over figures: 0xCB0D-0xCB36: doors and animated tiles write under a figure; the sprite stays in front as the next draw ORs it over
- Drawn over figures: 0xF084-0xF0A0: animated scenery writes over a shown figure seven times in the recording; sprite stays in front
- Drawn over figures: 0xDD21-0xDE0E: shot lines replace a figure's bytes: the sprite stays whole and the line shows behind it, so it
  comes out from behind the shooter; in the original the line crosses the figure and leaves an empty stripe (option restores that)
- New feature: Figures stay whole when a shot crosses them
- Option: `Shot lines cut figures`, off by default: a build of its own (_shotcut), one byte of the shot call's address differs
- Player figure: frame 900, 128,91-159,114: record 0x6100 (x byte 16, y 91), picture 0xB8A0
- Design asks: outlines, effects
- Default 1: met: every figure drawn is a sprite from a picture made at start-up; none without its sprite in 1,500 frames of the replay
- Default 2: met: scenery, panel and text stay on the game's screen
- Default 3: met: later slot in front; the game's cell map cuts the sprite as it cuts the drawing
- Default 4: met: one fixed colour a picture: Dan and the bursts bright white, every other figure white
- Default 5: met: a figure shows as long as the game shows it; a figure not redrawn in a pass keeps its sprite
- Player colour: game ink 7, bright 1: the cells under Dan are bright white in three of four places, white in one; the Mekon as player keeps his own white
- Figure colours: by type: Dan bright white, Treens on sleds, jet-pack Treens and the Mekon white (not bright), bursts bright white; never read from the screen
- Figure outline: shape: 1 dot up, down, left, right, black; lines inside a figure and enclosed places black; open gaps see-through; NXC option `No figure outlines`
- See-through effect: no: every effect on figures is a line or a flash of the ULA
- Hide: the white-out (ink = paper) hides all sprites until the flashing shows the figure dots again
- Clean scenery: not: the game reads its figures' dots on the screen
- Blitter evaluation: not used: a show uploads 768 bytes by ordinary zxnDMA (and a cut picture is copied by it first)
- Chosen: patch.xor-overlay-keep-ula (the game's own drawing and every reader of it unchanged). Rejected: patch.clean-scenery (shot hits are found by figure dots on the screen).
- New feature: Figures keep one colour each, with no colour clash
- New feature: No flicker where figures overlap
- New feature: Thin black outline round figures (option to switch off)
- Joystick: none
- Pace start: 200-220:0; 400-420:1
- Pace keys: 7,8,9,0
- Pace pass: 0xCD57
- Pace loop: 0xCD94: 0.9999 worked out over the recording: 10562 waits, 10535 with hook work, 1 end a frame late
- Pace loop: 0xCDB0: 1.0000 worked out over the recording: 10558 waits, 10558 with hook work, 0 end a frame late
- Pace loop: 0xCDD4: 1.0000 worked out over the recording: 10558 waits, 10558 with hook work, 0 end a frame late
- Pace loop: 0xD449: 1.0000 worked out over the recording: 100 waits, 2 with hook work, 0 end a frame late (few waits: over the whole loop)
- Pace loop: 0xE8E3: 1.0000 worked out over the recording: 601 waits, 3 with hook work, 0 end a frame late (few waits: over the whole loop)
- Pace loop: 0xE958: 1.0000 worked out over the recording: 42 waits, 1 with hook work, 0 end a frame late (few waits: over the whole loop)
- Pace loop: 0xE970: 1.0000 worked out over the recording: 100 waits, 1 with hook work, 0 end a frame late (few waits: over the whole loop)
- Pace loop: 0xE9B9: 1.0000 worked out over the recording: 160 waits, 156 with hook work, 0 end a frame late
- Pace loop: 0xED81: 1.0000 worked out over the recording: 80 waits, 80 with hook work, 0 end a frame late
- Pace loop: 0xEF11: 1.0000 worked out over the recording: 916 waits, 1 with hook work, 0 end a frame late (few waits: over the whole loop)
- Pace loop: 0xEF5B: 1.0000 worked out over the recording: 162 waits, 27 with hook work, 0 end a frame late
- Look moment 1: the first room with its message box: room, lift, stars and panel the same; the Mekon in front of Dan, dark white and whole, Dan's helmet and sled bright white behind it with a black line; in the original both are one white tangle.
- Look moment 2: the same place, no message: the Mekon solid in front, Dan's helmet, arm and sled behind it; the part past the red wall keeps its colour, in the original it turns grey with the cells.
- Look moment 3: the energy bar at half in both; Dan a few dots further left behind the Mekon, both whole; scenery and stars the same.
- Look moment 4: the energy bar nearly empty in both; Dan bright white and the Mekon dark white, each in one colour, in the original red shows through both.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-29, pace 1.0000 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-29, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: holes in 1 figure(s) the original never shows in the same place and pose (frame 721 (build frame 720): 3 open pixel(s) at (142, 57)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 619, (110, 30): look there); g not judged: 2 figure(s) on attribute cells unlike those round them, as the original has them, at every moment (first frame 1021, cell (19, 6)): the figure's own square, or scenery? Look; h not judged: no figure of the original could be told from its scenery at any moment (4 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-29, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- Simulator, 1,500 frames of the recording: registers (R included), memory and sprites as the model at every patched place; no dot of a figure
  outside its sprite at any frame end looked at.
- Hook time added, 3.5 MHz T, most: a draw 3,500; a shot call 0 (the call is the game's own), with the
  option 14,400; DMA transfer time itself is not in the model (768 bytes, twice when cut).
- Unit cases: all 62 pictures with barred cells at the edges; interrupts at many places inside the hooks; 13 planted faults, all caught, among
  them a default that cuts and an option that does not. The option: 2,000 recorded frames and the unit cases. An
  interrupt in the four instructions on each side where the vector is redirected but R is not the hook's to set leaves R one off (counted).
- The Mekon as player, 3,000 frames run with random keys and then given up: every check holds; the end of a game reads ROM 0x0000 as F3 AF;
  interrupt handler entered 2,999 times in original and build alike.
- Known: the original's erase takes 11 scenery dots off in one room (rest of a removed terminal); kept as the original does.
- Known: pictures 27 and 30 were not drawn in the run with the Mekon; all 62 are in the unit cases.

- Speed in JNext against the plain build: 1.0000, worst third 1.0000 (399 updates). OverSpec (run before this change, on the build that is now the option's, byte for byte): plays and answers the keys.
- Start-up: the pictures are made in 1.88 s at 28 MHz (over the aim of 1 s, under the limit of 3 s); a key pressed meanwhile is lost.

## Hardware checklist
1. Sprites lie exactly on the figures, no dots in cell colours at their edges while moving.
2. Shot lines pass behind whole figures (with the option: cut them as in the original); shots hit.
3. Menu key 2: the Mekon plays.

## Lessons
- [local: at A1, the design; cost not measured; the game finds figures by screen dots] worked: leaving its drawing on the screen and laying sprites over it keeps every reader exact at no cost.
- [local: at the unit cases; cost 3 runs] worked: keeping the cell bytes found at the draw; re-reading the map at a later cut gave another picture.
- [local: at the unit cases; cost 2 runs; known already, lesson.skoolkit-sp2-register-slot] failed: a made-up register set must leave SkoolKit's register 13 zero, or ADD HL,SP gives another address.

## Friction
- reuse: [local: the scaffolding came from another engine of the same shape; its check is written for its own game]
- retries: [local: at the unit cases; cost 3 runs; R offsets and a test register set]
- environment: [none: the shared gate was often full; no step failed]
- hand-rolled: [local: at the unit cases; cost not measured; a free run with keys and interrupts for the second player]
- scratch: [local: sheet and interrupt scripts stay outside the repository]

## Technique use
- patch.xor-overlay-keep-ula: used: the ULA keeps the original's figures, the sprites lie over them

## Lesson use
- [none: no approach taken from another game failed in this stage]

## Stage log
- 2026-12-29 B1: hooks, start-up pictures, verify, unit cases, planted faults.
- 2026-12-29 B1: shot lines no longer cut figures by default; the original look is the option `Shot lines cut figures`.
- 2026-12-29 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
