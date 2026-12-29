# IK+ (48K, one-screen karate game with three fighters and a ball round)

Techniques: none (no card applied as a recipe: the game's own compose and copy run, two stores left out)

## Next session
Stage: B1 (engine built, checked in the simulator and in windows of the recording). Next: the whole verify, then a board test.

## Snapshot and start (0b)
48K; PC 31763 (0x7C13) in the file to process; IM 1, DI, I = 0x3F. The game sets IM 2 with I = 0xFE; the vector word is 0xFFFF: the CPU reads a JR whose offset is the byte at address 0 (the ROM's 0xF3), so byte 0 of whatever stands at slot 0 while an interrupt can come decides where the CPU goes. The hooks' page holds 0 there and a JP to its interrupt entry at 1.
- Recording proof: 156/159 chunks of the file in the recording's start memory: proved.
- ROM: the noise sound (0x8601) reads R and ROM bytes; the build's alternate ROM is the 48K ROM byte for byte but for the entries at 0x386E (free 0xFF bytes).

## Suitability and coverage (stage 0)
- Moving figures: yes (three fighters; balls and a shield in the ball round). Clash: slight: one ink and one paper in the play area, but for the referee's cells.
- Recording: a person's, 174,059 frames; one background throughout.
- Decision: suitable

## Patch plan (STANDARD 4-5)

- Chosen: none: own design (ready-made pictures as sprites, the two buffer stores left out, the time given back at the copy). Rejected: patch.attribute-shadow (excluded by the card tool: no hook page slot is free).
- Routine 0x6A1D: other. Evidence: 0x6A86 LD (HL),A
- Routine 0x6AEC: figure plotter. Evidence: 0x6B2B LD (HL),A
- Routine 0x6B46: figure plotter. Evidence: 0x6B78 LD (HL),A
- Routine 0xAC7F: figure plotter. Evidence: 0xAC8A LD (HL),A
- Routine 0x8560: screen copier. Evidence: 0x8560 LDI
- Routine 0x6BA7: character printer. Evidence: 0x6BBB LD (DE),A
- Open call 0x7C03 -> 0x6B99: none: the credits' text loop, run before the recording and the build's snapshot start. Disposition: fallback: original look drawn, the hooks touch none of its text printing.
- Render model: a pass clears the back buffer 0xF300 (32 x 88 lines = screen lines 104-191), draws the fighters, then in the ball round the shield and the balls, the referee and his balloon, and copies the buffer to the screen (0x6A00). A fighter is built each pass from 8-byte cells (record 0xAFF0 + 12 x pose, cells from the table 0xAF62) through a table page that gives the suit: 0x64 white, 0x63 grey (the data byte itself), 0x65 black.
- Room table: none: one background.
- Figure plotters: none: 0x6A1D (the fighter draw's entry, hooked at its only caller 0xA5B6; its own store draws the reflection), 0x6AEC, 0x6B46 and 0xAC7F draw into the buffer 0xF300, which 0x8560 copies to the screen
- Drawn over figures: 0x9CBC-0x9CFF: the referee and his balloon, opaque, over the fighters; the build cuts their rectangles out of the sprites.
- Figures hidden in the original: two fighters drawn in one pose at one place show only the later one (all 176 such passes of the recording); the check asks a sprite of every figure that keeps a dot after the later ones are drawn.
- Balls over one another or over a figure: the game takes each ball's halo from its shifted screen bytes, the ready picture has the halo of its unshifted bytes, so at some overlaps the sprites show a dot the original's halo clears (or the other way round). Accepted as it is (the exact cure is eight times the ball pictures); the check allows exactly the dots the two halos account for, and asks that the ready picture be the game's own bytes and that the shift lose no ink.
- Left to the original drawing (stores stay; the sprite leaves these cells out): poses 39/43/47, whose first 7 cells the game fills at run time (0xA3BB), and 40/41/42, whose star cells 0xA4A4 blanks while a fighter's flag is 0. Poses 50-52, 63, 64 and unknown pictures: the original draws the whole figure.
- Design: hooks at 0x9126 (notes emptied), 0xA5B6 (a fighter noted: pose, table page, column, direction), 0x9AB9 (referee), 0xAC1B and 0xAC50 (a ball's picture byte, then its place and phase; read where the game still holds them), 0xABE7 (shield), 0x6A00 (copy). Only the stores 0x6B2B and 0x6B78 are made NOP, per draw, while the pose has a sprite; they stay for poses 39, 43 and 47 (their first seven cells are filled in play with points and stars: the sprite holds the rest and lies on the screen's figure) and for any pose with no picture (50, 51, 52, 63, 64 and numbers over 69), which is counted. Compose loops, reflections, balls' and shield's bytes, referee and texts all run as before.
- Copy: the hook uploads the noted patterns into the half of the pattern memory not on show (28 MHz), runs the game's own copy at 28 MHz, writes the sprite attributes at once behind it and waits out the rest of the original's copy time. No hook holds interrupts off.
- Interrupts: the game counts them (its clock at 0x798F, the music at 0x6DAE, the water at 0xAE78). The Next's pulse is 32 CPU T, about 1 us at 28 MHz, so a DI window there loses the frame's interrupt. With DI in the hooks the emulator (JNext) lost 13, 28 and 31 of about 2,900 (a started game, three fighters, the ball round): most in the short hooks (some 5,000 cycles of 28 MHz each), the rest in the long copy hook, which took up to 302,000 cycles (10.8 ms) against at most 99 lines (6.3 ms) left before line 248. With no DI: 0 lost, the original's count in all three runs of 3,400 frames. Not measured on a board.
- Interrupts inside a hook: the page's byte 0 sends them to hlib_r_isr (R kept), which calls the game's routine 0x69AD with the ROM at slots 0 and 1, at the game's speed and on the game's stack: its noise sound reads ROM bytes.
- Design asks: effects, outlines, colour differs, colour none
- See-through effect: no: every figure is masked over the floor (0x6B29 AND B, then OR C).
- Clean scenery: possible: the buffer at 0x9133 holds the floor alone.
- Player figure: frame 146674, 104,133-151,183: the fighter with the white suit (number 0), steered by O and P alone.
- Player colour: game ink 7, bright 0: the play area's cells (rows 13-23) are all 0x38, ink 0 on paper 7, in two play states of the recording; the white suit is the unlit dots there, so the original shows it in colour 7. The build draws the suit bright (palette 0xFF) on the floor's 0xB6 (design decision 1 of this build), with the original's black lines round him.
- Figure outline: none: the original draws its own black lines round each figure on a light floor, so an added outline would only thicken them; where a white suit's edge has a gap nothing is invented. Option `Figure outlines` paints the ring in black.
- Figure colours: by the table page that draws the fighter (the record drawn): white suit bright white, grey suit dark red, black suit dark blue; skin dark white and lines black as the original draws; balls and shield black.
- Masks: fighters: the game's own mask (page 0x66), its rim kept as floor colour; faces, hands and bellies that lines and suit close in are solid (the floor shows as skin there in the original); the places between arm and knee (poses 38, 56) and arm and leg (67) are background and stay open.
- Figure mask: f frame all 0,10-13,50 body: suit, masked at 0x6B29
- Figure mask: f frame all 0,11-13,46 body: suit, masked at 0x6B29
- Figure mask: f frame all 0,27-11,50 body: suit, masked at 0x6B29
- Figure mask: f frame all 0,27-28,41 body: suit, masked at 0x6B29
- Figure mask: f frame all 1,18-10,30 body: suit, masked at 0x6B29
- Figure mask: f frame all 1,18-14,49 body: suit, masked at 0x6B29
- Figure mask: f frame all 1,30-4,39 body: suit, masked at 0x6B29
- Figure mask: f frame all 1,32-6,50 body: suit, masked at 0x6B29
- Figure mask: f frame all 2,3-53,30 body: suit, masked at 0x6B29
- Figure mask: f frame all 2,17-34,46 body: suit, masked at 0x6B29
- Figure mask: f frame all 2,23-17,47 body: suit, masked at 0x6B29
- Figure mask: f frame all 2,25-21,51 body: suit, masked at 0x6B29
- Figure mask: f frame all 2,56-9,66 body: suit, masked at 0x6B29
- Figure mask: f frame all 3,0-50,13 body: suit, masked at 0x6B29
- Figure mask: f frame all 3,1-44,21 body: suit, masked at 0x6B29
- Figure mask: f frame all 4,9-35,48 body: suit, masked at 0x6B29
- Figure mask: f frame all 4,30-32,46 body: suit, masked at 0x6B29
- Figure mask: f frame all 4,31-24,48 body: suit, masked at 0x6B29
- Figure mask: f frame all 4,37-13,51 body: suit, masked at 0x6B29
- Figure mask: f frame all 5,10-52,36 body: suit, masked at 0x6B29
- Figure mask: f frame all 5,12-38,36 body: suit, masked at 0x6B29
- Figure mask: f frame all 5,28-7,34 body: suit, masked at 0x6B29
- Figure mask: f frame all 5,33-21,48 body: suit, masked at 0x6B29
- Figure mask: f frame all 5,37-24,48 body: suit, masked at 0x6B29
- Figure mask: f frame all 6,36-29,47 body: suit, masked at 0x6B29
- Figure mask: f frame all 7,29-23,47 body: suit, masked at 0x6B29
- Figure mask: f frame all 9,21-48,50 body: suit, masked at 0x6B29
- Figure mask: f frame all 9,30-18,48 body: suit, masked at 0x6B29
- Figure mask: f frame all 10,7-14,14 body: suit, masked at 0x6B29
- Figure mask: f frame all 11,25-31,46 body: suit, masked at 0x6B29
- Figure mask: f frame all 12,13-24,23 body: suit, masked at 0x6B29
- Figure mask: f frame all 12,16-30,30 body: suit, masked at 0x6B29
- Figure mask: f frame all 12,19-42,50 body: suit, masked at 0x6B29
- Figure mask: f frame all 12,44-20,51 body: suit, masked at 0x6B29
- Figure mask: f frame all 13,1-41,26 body: suit, masked at 0x6B29
- Figure mask: f frame all 13,17-31,37 body: suit, masked at 0x6B29
- Figure mask: f frame all 13,17-35,29 body: suit, masked at 0x6B29
- Figure mask: f frame all 14,6-55,44 body: suit, masked at 0x6B29
- Figure mask: f frame all 15,22-37,34 body: suit, masked at 0x6B29
- Figure mask: f frame all 15,28-28,48 body: suit, masked at 0x6B29
- Figure mask: f frame all 15,28-30,41 body: suit, masked at 0x6B29
- Figure mask: f frame all 16,17-24,24 body: suit, masked at 0x6B29
- Figure mask: f frame all 16,21-28,46 body: suit, masked at 0x6B29
- Figure mask: f frame all 16,24-25,44 body: suit, masked at 0x6B29
- Figure mask: f frame all 16,26-35,44 body: suit, masked at 0x6B29
- Figure mask: f frame all 17,11-37,47 body: suit, masked at 0x6B29
- Figure mask: f frame all 18,8-25,16 body: suit, masked at 0x6B29
- Figure mask: f frame all 21,32-33,48 body: suit, masked at 0x6B29
- Figure mask: f frame all 23,20-46,46 body: suit, masked at 0x6B29
- Figure mask: f frame all 24,11-45,26 body: suit, masked at 0x6B29
- Figure mask: f frame all 25,32-41,44 body: suit, masked at 0x6B29
- Figure mask: f frame all 26,14-37,31 body: suit, masked at 0x6B29
- Figure mask: f frame all 26,26-44,49 body: suit, masked at 0x6B29
- Figure mask: f frame all 29,20-45,50 body: suit, masked at 0x6B29
- Figure mask: f frame all 31,12-47,50 body: suit, masked at 0x6B29
- Figure mask: f frame all 31,35-49,51 body: suit, masked at 0x6B29
- Figure mask: f frame all 32,18-47,47 body: suit, masked at 0x6B29
- Figure mask: f frame all 33,3-66,23 body: suit, masked at 0x6B29
- Figure mask: f frame all 35,20-68,30 body: suit, masked at 0x6B29
- Figure mask: f frame all 35,22-42,44 body: suit, masked at 0x6B29
- Figure mask: f frame all 37,17-61,37 body: suit, masked at 0x6B29
- Figure mask: f frame all 38,7-63,47 body: suit, masked at 0x6B29
- Figure mask: f frame all 43,9-46,24 body: suit, masked at 0x6B29
- Figure mask: f frame all 65,20-68,23 body: suit, masked at 0x6B29
- Figure mask: f frame all 0,10-12,18 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 1,0-49,21 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 2,0-55,14 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 5,40-9,45 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 9,26-16,30 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 10,16-20,21 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 11,10-21,19 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 11,47-18,50 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 12,19-21,33 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 12,29-19,32 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 15,18-28,29 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 15,34-20,38 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 16,9-31,25 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 16,13-30,19 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 16,49-20,52 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 17,7-25,18 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 18,12-36,23 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 19,14-45,21 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 20,6-26,20 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 21,11-33,18 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 21,31-32,36 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 22,14-27,18 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 24,16-34,20 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 25,9-31,19 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 26,3-38,17 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 36,31-42,38 body: skin: the floor shows as skin in the original
- Figure mask: f frame all 39,46-43,49 body: skin: the floor shows as skin in the original
- Default 1: not covered: 0xAC7F has no hook of its own: it is the store loop of the ball routine, whose figures are noted before it, at 0xAC1B and 0xAC50 (balls) and 0xABE7 (shield): each of them is a sprite, as are the three fighters; poses 50-52, 63 and 64 (drawn whole by the original) stay its own.
- Default 2: met: floor, reflections, texts, referee, balloon, panel and water stay the game's own on the screen.
- Default 3: met: the game's draw order, later in front; the referee and balloon in front of all.
- Default 4: met: fixed colours, none read from the screen; a margin of one dot round every picture.
- Default 5: met: a figure is shown as long as the game keeps it in the buffer.
- Suit areas: black-table dots not in the white table; kept when they hold a 3 x 3 checker of the grey table or 12 dots and more, else skin (smaller ones are stray dots in faces).
- Texts: the suit names printed by the referee at 0x9D26 are WHITE, RED, BLUE (lengths and offsets changed with them); the belt word at the top right is not touched. Option `Original suits` keeps the game's bytes.
- Referee: a changed referee picture clears buffer lines 0-23, fighters' heads with them, for one picture (0xA31B). The sprites keep the heads; option `Heads blink as before`.
- Blitter evaluation: not used: at most 35 sprites and 14 on a line; patterns go by OUTINB, 128 bytes each, only those not already there.
- Roles: entries 1 line, 2 skin, 3 suit (grey dot lit), 4 suit (grey dot unlit), 5 the mask's rim, 6 outline ring (see-through by default); entries 7-15 free for painting. One picture serves the three suits, so a painted picture paints all three.
- Registers: every register at every hook's return is the original's, R included, also after an interrupt inside a hook (the game reads R at 0x8601 only, for the noise sound).
- New feature: Each fighter has his own suit colour
- New feature: Referee names the suits WHITE, RED and BLUE
- New feature: Heads no longer blink as the referee moves
- Hide 0x9126: the original keeps its figures until the next copy: the build clears the notes, and the sprites change at that copy.
- Hide 0x6A00: the copy: sprites and screen change together.
- Draws 0x8560-0x859E: the copy, stays; also clears the buffer.
- Draws 0x6A86, 0x6AD3, 0xACB8: reflections, stay.
- Draws 0x6B2B, 0x6B78: fighters, sprite.
- Draws 0xAC8A: balls and shield, sprite over the game's own dots.
- Draws 0x9CE5, 0x9D12, 0x6BE5-0x6BF2: referee, his texts and colours, stay.
- Draws 0xAEB7-0xAEC7: water, stays.
- Event menu: the referee asks for player 2; no figures, so no sprites at that copy.
- Event level end: points, belts, then the ball round: figures until the next copy.
- Event game over: the demo again, figures by the copy.
- Pace start: 20-40:0; 60-80:0; 100-120:N
- Look frames: 300: the game's random numbers (seed word 0x85A1) are stepped by the main loop, so the bouts of plain and sprite build part after some 38 passes
- Pace keys: 6
- Pace scene: the start keys end in the game's demo, not in a bout with a player: there both runs fight the same bout blow for blow (JNext, looked at over 750 frames), while in a player's bout the game's random numbers soon part them.
- Pace pass: 0x81DF
- Pace: the play loop waits for nothing: its speed is its drawing time, so the build waits out what its 28 MHz copy saves less what its hooks take. The game's only waits are delays between bouts and in scenes (HALT at 0x83C4, E frames; one HALT at 0xA6EC). The emulator (JNext), build against plain: a game started by keys 0.9926 by the speed test (worst third 0.9641; 275 updates), three fighters from a state of the recording 0.9962 (57 passes of equal state), the ball round 0.99 to 1.01 in each ten of its first 170 passes of equal state. With interrupts off in the hooks the same measures read 1.0008, 0.9989 and 0.9973.
- Pace loop: 0x83C4: not measured: looppace charges a wait with all hook time since the HALT before, here a whole bout of play (the play loop has no HALT; most extra 18,303,521 T on one wait), so its 0.9566 over 18 such waits of the first 30,000 frames (15 counted late) is not the delay's pace.
- Pace loop: 0xA6EC: 1.0000 worked out over the recording: 3 waits, 3 with hook work, 0 end a frame late (few waits: over the whole loop)
- Pre-check's simulator speed with no keys, 1.024 (emulator 1.003), read on the build with DI in its hooks: it counts the passes each side makes in 1,500 frames of two free runs, not the time of the same passes. On the present build the same count reads 1.008 (250 and 252 passes), and the game state at the pass address is the same for the first 38 passes only: after that the bouts differ, and stretches of 25 passes read 0.96 to 1.06. From equal states the simulator reads 0.999 (divergence check's strict windows).
- The referee's balloon removed: the game clears lines 104-127 after it has drawn the figures and the shield, so the original shows a shield or heads cut for that one picture (held about 100 frames at the end of a bout); the sprites keep them whole, and `Heads blink as before` restores the cut.
- Pace model: the simulator reads the same builds 3-5 % slow (original/build 0.945-0.973 over windows of the recording) and the emulator 1.00. What the simulator does not count, measured on the copy call 0x6A00 of a started game: the original's takes 53,980 T in the simulator, 62,223 T with 48K memory contention (SkoolKit CMIOSimulator: the copy writes the screen at 3.5 MHz), 74,488 T in the emulator, where the interrupt handler (11,291 T of each 70,908 T frame) takes its share of the longer time (62,223 / (1 - 0.159) = 74,000). The build copies at 28 MHz, without contention, so the time it must wait out is that much larger than the simulator's: the copy time constant is the emulator's (2440 units; the simulator's alone, 1911, ran the build about 4 % fast in the emulator). The board test settles it.
- Joystick: none: the game reads Kempston itself (port 0x1F at 0x6C1E and 0x6C2D; present when 0x7BCA's read allows)
- Look moment 1: three fighters in the same poses and places: white, dark red and dark blue suits, black lines, faces and hands as in the original; gate, sun and water the same.
- Look moment 2: the blue fighter kicks over the one lying down, the white one stands before them: same poses, the later figure in front as in the original; the 800 stands clear.
- Look moment 3: the blue fighter in the air, the red one flat with the stars above him, the white one bent forward: same places, reflections and panel the same.
- Look moment 4: the white one down, the blue one in his stance over his feet, the red one getting up: same poses; the 400, the stars and the reflections stay the game's own.

## Lessons
- [local: a suit drawn by three table pages] worked: the bytes where two of the game's own pages differ mark the suit exactly.
- [local: the hooks page at slot 0 with IM 2] worked: byte 0 of the page holds the ROM's 0xF3, the offset the game's JR at 0xFFFF reads.
- [local: at the verify of the hooks; cost 2 runs; the interrupt state restored unevenly] failed: a restore with one fetch more when interrupts were on than off shifted R; both ways now fetch the same.
- [local: at the verify of the ball hook; cost 2 runs; the ball's x read from the accumulator] failed: A there is the column; the whole dot x is in the word the game pushed.
- [local: a ready-made halo on a shifted blit] worked: the game smears a mask inside one byte only; compare the halo's byte edges apart.
- [local: a referee redraw that clears lines 0-23] worked: found by the compare: figure heads vanish for one picture in the original.
- [local: an interrupt lost in a hook at 28 MHz; the speed meter's 39.9 ms gap] failed: DI in the hooks, long or short, loses the interrupt that comes inside it; the hooks now leave the interrupt state alone and send an interrupt through hlib_r_isr.
- [local: the game's interrupt routine reading the ROM while the hooks' page is at slot 0] worked: the wrapper puts the ROM at both slots and the stack back in the game's memory round the call.
- [local: R after an interrupt through a wrapper round the game's routine; cost 2 runs] worked: the wrapper takes its own fetches off R, every path fetching the same; the divergence check gave the last 2.
- [local: a HALT meter on a game whose play loop has no wait] failed: it charges the delay behind a bout with the whole bout's hook time.

## Friction
- reuse: [local: the frame of the_curse_of_sherwood] records, lists and verify taken over
- retries: [local: at the verify; cost 3 runs; R deltas] set from the verifier's differences
- environment: [none: nothing of the machine or the tools' set-up stood in the way]
- hand-rolled: [local: at the verify; cost not measured; a composite of sprites over the build's screen] checked dot for dot against the original's buffer
- scratch: [none: no script is needed again]

## Technique use
- [none: no card chosen; own design]

## Lesson use
- lesson.recording-proved-against-file-to-process: used | helped

## Stage log
- 2026-12-23 stage A0 and A1 (survey and first design).
- 2026-12-29 design remade and checked by an independent reader (build after repairs).
- 2026-12-29 engine built: sprites from ready-made pictures; verified against the original in the simulator.
