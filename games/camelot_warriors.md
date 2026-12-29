# camelot_warriors (48K, Dinamic flip-screen action adventure, 1987)

Techniques: none (no card applied as a recipe: sprites over the game's own dots; the paint and the collision read share a copy of the cells)

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Knight, frog, creatures and set pieces as solid sprites.

## Snapshot and start (0b)
48K, PC 0x0039 (ROM IM 1 handler), IM 1, DI, SP 0xEB98; border black. Plain-.nex boot: simulated boot OK with the start-up tail at 0x5CBD (the game
reads 43 bytes of the printer buffer before it writes them, so 0x5B00-0x5BFF is kept). The snapshot stands on the title page; SPACE (frames 30-45)
starts play at about frame 50; an idle knight is killed and "VIDAS: n" waits for SPACE.

## Suitability and coverage (stage 0)
- Moving figures: likely (pixel memory redrawn through 91% of the analysed seconds). GATE: OK, every CALL site to the top plot routines in code that ran was reached.
- Machine-played calls: 0 (the recording is a person's play to the ending; GATE OK, no open call)
- Decision: suitable

## Patch plan (STANDARD 4-5)
- Routine 0xB572: figure plotter. Evidence: 0xBA22 LDIR
- Routine 0xB7FF: screen copier. Evidence: 0xB839 LDIR
- Routine 0xB845: screen copier. Evidence: 0xB85E LDIR
- Routine 0xB627: attribute writer. Evidence: 0xB67A LD (HL),3
- Routine 0x82A6: attribute writer. Evidence: 0x82F7 LD (HL),A
- Routine 0x8BB8: rectangle filler. Evidence: 0x8BC4 LDIR
- Render model: one figure a draw (0xB572 -> 0xB6E4, interrupts off): the picture (0xC402; header lines/8, width in bytes) is shifted into the buffer 0xBE82 (7 bytes a line)
  with a mask made from its own dots, copied to the screen over the clean copy at 0x5DC0; the paint 0xB627 gives the cells round a creature the
  colour byte 0xC4B8 (cells below 0x40 only). Callers: knight 0xD871, his removal 0xD998, creature 0xE193 (index 0xC42C, 0-2), its removal 0xE3D2.
- Room table: the room's colour cells stand clean at 0x75C0 (0x89DC copies them to the screen); position of a figure: 0xC400 (y), 0xC401 (x).
- Figure plotters: none: a figure is composed in the buffer 0xBE82 and copied to the screen
- Design: hardware sprites over the game's own drawing. Entry hook (0xB572) keeps what is drawn. At the draw's copy to the screen (0xB7F6)
  the figure's pictures go by DMA into the pair of pattern groups not on show, the copy waits until the beam is off a moving figure, and the
  sprites switch right behind it (no new dot shows before its sprite). The copy runs with the ROM at 0x0000, as in the original. The paint (0xB6FD) runs
  on a copy of the cells (operand 0xB639), so the screen keeps the room's colours; the collision read (0xD97F, 0xBD4C, operand 0xBD89) takes that
  copy with the paint in it: the same answers as the original, in every room, and no coloured square is ever on screen.
  The game's own paint, collision read and its copy to the screen (0xB7F6 -> 0xB7FF) run at 28 MHz; a still figure waits half a millisecond; the copy is narrowed to the cells the read reaches (0xC402 rows, 0xC404 columns).
  The knight's restore (0xD861) clears the copy under him; the room load (0xC9F5, 0xD268, 0xE6E5), the panel (0xCC83, 0xCC9B) and the title
  page (0xC686) take every sprite off. Title page: no sprite, the game's own figures and paint.
- Slots: knight 0, creatures 2, 0, 1 -> 1, 2, 3 (the game's drawing order, later in front); 16 sprites and 2 x 16 patterns a slot (128 patterns).
- Pictures: all 269 of the two tables (creatures 0xA600, knight 0xBE1E), ready-made at build: 988 patterns (each with room for the outline), at most 16 a picture. A picture of no
  table, a fourth creature, or a creature without a colour byte and without fixed colours keeps the original's own drawing and paint.
- Cut pictures: fewer lines than the picture has (sinking into water, the knight coming in) show the top lines only; under 3 or over the picture's
  own, no sprite. Solid cells (ink = paper in what the original shows there, the castle stairs) cut the sprite, cell by cell, as the original hides.
- Design asks: outlines
- Default 1: met: knight, frog, creatures and set pieces of the recording are sprites from ready-made pictures; no figure without its sprite over the whole recording
- Default 2: met: the screen keeps the game's own dots and the room's colours
- Default 3: met: the game's drawing order: later in front
- Default 4: met: knight dark white (no colour of his own), frog green, creatures their own colour byte, set pieces the original's colours part by part
- Default 5: met: a figure shows as long as the game shows it; rooms, panel, title take it off
- Player colour: dark white: the game gives the knight no colour of his own: his paint switch is off (0xB627 holds RET) and his cells get the room's colours back (0x82A6): white ink mostly, green or red over such scenery
- Player figure: frame 1703, 72,16-87,55: the knight's own record (0xC401, 0xC400 = 72, 16), picture 0xAF5C of 40 lines
- Figure colours: knight dark white; frog normal green (knight table 40-45); creature the ink of 0xC4B8 at each draw, not bright; torch, splash, candle, candle holder and biting plant the original's own ink dot by dot, their paper showing through
- Figure outline: shape: 1 dot up, down, left, right, black; NXC option `No figure outlines`; none on the set pieces whose paper carries colour
- Figure without outline: dark magenta biting plant: a set piece drawn with ink and paper in its own cells (magenta leaves, green stalk) on the cave's black floor, always at one place; a black ring would be black on black
- Masks: the game's own compose blackens each line from one dot left of the figure to one dot right of it; the sprite holds the dots, enclosed places of up to 40 dots and the outline, the rest see-through (the game's black shows there)
- See-through effect: no: 0xBB6F and 0xBBA4 (the survey's candidates) are the title's scrolling text, not figures
- Hide: nothing: no colour byte has ink and paper alike; solid cells hide (see above)
- Clean scenery: not: the game draws and reads its own figure dots on the screen; the sprites lie over them
- Drawn over figures: 0xB839-0xB839: another figure's copy wipes overlapping dots until the next draw; the sprites stay whole above it
- Blitter evaluation: not used: a show uploads at most 2,048 bytes by ordinary zxnDMA (about 12,000 clocks at 28 MHz), beside the game's own shifting of the picture (docs/DDMA.md)
- Chosen: none: own design. Rejected: clean-scenery cards (the game finds nothing in the screen's dots but copies every figure with its own black edge, which the sprite covers).
- New feature: Creatures no longer colour the scenery round them
- New feature: Figures are solid sprites, each in one colour
- Joystick: none
- Look moment 1: the knight in mid-jump over the cave ledge: same place and pose as in the original, solid, dark white; the ledge and the red ground keep their colours.
- Look moment 2: the knight lands on the ledge as in the original; the two emulator runs have drifted apart by then, so another kind of creature stands beside him, in one colour of its own.
- Look moment 3: the next room: the knight falling at the left edge, the wasp, the biting plant with its green stalk and the bubble in the water stand where the original has them, in its colours.
- Look moment 4: the page with the lives left: no sprite stays on it.
- Pace start: 30-45:SPACE, 125-135:SPACE, 258-278:Q
- Pace keys: Q
- Pace pass: 0xD874
- Pace: 0xD874 is behind the knight's draw, once a step (3 to 4 frames). JNext, walking, jumping and striking: 109 steps in both builds over frames 556-1,412, never more than one frame apart (0.998 of the original).
- Registers: every hook leaves all registers and R as the original does (compared at every patched place over the whole recording); IY = 0x5C3A behind 0xB7F9.
- Interrupts: the draw runs with interrupts off; elsewhere an interrupt inside a hook runs the ROM's routine from the hooks' page and R gets its fetches (hlib_r_isr).
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Divergence advisory: 2026-12-28 2 unknown of 279 divergence(s); first: divergence at pass 94, frame 399 not proven timing or fault: registers R differ at the return of hook 0xD97F (at 0xD982): build R=08, original R=6E (after an interrupt was taken inside a hook call (hook 0xD97F): the original gets it as many T after the site, at most at the return); evidence {'byte':
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 1 of 12 figure(s), never read at any moment (first frame 1179 (build frame 1186) at (181, 181)); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 342, (164, 155): look there); f not judged: 3 figure(s) only crossed cells whose ink is their colour (first at frame 309 (171, 147)): one read from the cell would look the same; g not judged: 3 figure(s) on attribute cells unlike those round them, as the original has them, at every moment (first frame 1179 (build frame 1186), cell (9, 19)): the figure's own square, or scenery? Look; h not judged: the gaps of 5 of 8 figure(s), never told from the scenery in the sprite's place and pose (first frame 879 (build frame 891) at (89, 85)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
The whole recording (45,421 frames): every pass of the patched places compared dot for dot and registers with R exactly; 28 of 28 planted faults caught; all 269 pictures at the corners and cut lines. Speed, draws in 700 frames of JNext against the plain build, from states cut from the recording, no keys: start 0.98, three creatures 1.00, large creature 1.02, dragon 1.00, candle 1.02, water 0.99, frog 1.00 (43 draws), stairs 1.00 (30 draws). The speed test cannot gather its 1000 frames: the knight dies within seconds with fixed keys.

## Hardware checklist
- Boot the sprite build, SPACE on the title page: the title's creatures look as in the original, play starts.
- Walk, jump, fight: the knight dark white, creatures in their colours, no coloured squares round them.
- Water room: sinking cuts the knight from below; become a frog: green.
- Castle stairs: the figure's part in the white blocks is hidden. Torch, candles, splash, plant in their colours.
- Menu option "No figure outlines".

## Lessons
- [local: ready-made pictures with two pattern groups a slot] worked: ready-made pictures for both of the game's picture tables whole (269) with a slot of two pattern groups per figure and a DMA upload on a picture change; applies where few figures are drawn one at a time.
- [local: at the speed test; cost 4 runs; hooks cost 1.2 ms an update] worked: running the figure paint, collision read and screen copy of the game at 28 MHz from their call sites brought pace from 0.88 to 1.00.
- [local: at the JNext look; cost 3 runs; one-frame fringe of new dots] worked: the game copied a figure to the screen before its sprite moved; uploading before the copy, waiting for the beam and switching after it removed it.
- [local: at the unit cases; cost 5 runs; crash with the copy hook] failed: running a game routine with the hook page at 0x0000 lets a write meant for the ROM destroy the hooks; map the ROM back around it.
- [local: the paint and the collision read share a copy of the cells] worked: a game that reads the cells its figure paint writes can have both redirected (two operands): the decisions stay exact and no painted cell is ever on screen; simpler than keeping the paint in some rooms.
- [local: at the unit cases; cost 2 runs; the game's buffer holds 7 bytes a line and 48 lines] failed: a made-up draw of a picture larger than that hangs the game's own compose; such pictures are tried by the hooks alone.

## Friction
- reuse: [none: the hook-page layout, R and speed libraries and the checker's frame came from the earlier ready-made engines]
- retries: [local: at the first JNext run; cost 1 build; a stale build from before an asm repair was looked at]
- environment: [none: nothing of the machine or the tools' set-up stood in the way]
- hand-rolled: [none: disassembly by nexclash.simrun.disasm]
- scratch: [none: no script is needed again]

## Technique use
- [none: no card chosen; own design]

## Lesson use
- lesson.figure-colour-cells-read-back-as-map: used
- lesson.interrupts-taken-is-a-pace: used

## Stage log
- 2026-12-29 design and independent check (six repairs named).
- 2026-12-29 engine built: all six repairs, checker and planted faults, emulator looks.
- 2026-12-29 speed: copy of the cells read narrowed to the rectangle; paint, collision read and draw copy at 28 MHz; dragon without outline.
- 2026-12-29 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
