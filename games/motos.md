# Motos (128K tape, played in 48K mode; pictures made at start-up)

Techniques: none (no card applied: the game's screen stays its own, sprites stand where its drawers would have drawn).

## Next session
Stage: B1 built; whole recording verify and checks next. Every figure a solid sprite.

## Snapshot and start (0b)
- 128K, port 0x7FFD = 0x10 (bank 0, ROM 1): the game runs as a 48K program. Banks 1, 3, 4, 6 are empty, no paging while it plays.
- IM 2 (I = 0xBE, vector word at 0xBEFF = 0xBFBF, JP 0x958B). The handler keeps every register, reads the keys and plays the music; its counter is at 0xA3F2.
- Start file: the program's snapshot (stands in the ROM's PAUSE, the game begins at 0x8000).
- Both builds carry Sinclair's 48K ROM as their alternate ROM (the sound code reads ROM 0x0000-0x0107). The hooks' entries lie in its free bytes from 0x386E.
- Printer buffer 0x5B00-0x5BFF is free: the tail stands at 0x5B00.
- Start keys: 0 at the menu; the game plays with Q, A, O, P, M.

## Patch plan
- Routine 0x91EA: figure plotter. Evidence: 0x91F7 LD (HL),A
- Routine 0x9275: figure plotter. Evidence: 0x9282 LD (HL),A
- Routine 0x9319: figure plotter. Evidence: 0x9326 LD (HL),A
- Routine 0x89EC: figure plotter. Evidence: 0x8A0A LD (DE),A
- Routine 0x8A77: screen copier. Evidence: 0x8A9B LDI
- Render model: figures are ORed into a ring buffer 0xA900 (24 bytes x 192 lines, colours 0xBB08); what each covers goes to a save area; once a pass the buffer is copied to the screen (0x8A77), then the covered bytes are written back.
- Chosen: none: own design: the drawers run as they did but for their 18 stores (NOP): the buffer holds no figure; sprites show what was noted at the drawers, behind the copy. Rejected: leaving the drawers out (every register and save area they leave would have to be made again).
- Design: hooks at the six drawer entries (note), the three restores (forget), the spike blocks, the buffer clear, the screen clear, the three calls of the copy (0x8545, 0xA71D and 0x86F1 for the parts screen) and the printer's colour read 0x9666 (sprites over the printed cell go). The list is the figures the original's buffer would hold.
- Readers: every saved background byte is scenery, the restores write it back unchanged (compared at every restore).
- Figure plotters: none: 0x91EA-0x93B3 and 0x89EC-0x8A42 draw into the buffer 0xA900, which 0x8A77 copies to the screen
- Spike blocks (0x89EC) are drawn over figures in the buffer: they are shown as sprites of their own, over the figures noted before them
- Pictures: 200, made at start-up from the game's own bytes; 590 patterns, loaded as shown into 112 places of the sprites' memory; a new one takes a place that neither this picture nor the last one uses. The level's enemies are made from their unshifted sources (table at 0x8313, chosen by 0xA3D4), four shifts each.
- Spike blocks: the dots black, the cleared mask dots dark white only in the middle 16 x 16 (the game colours those cells only).
- Right edge and last line: the ring shows the rest at the left one line lower, and at the top: the build shows a second set of the same patterns there, inside a clip window of 192 x 192.
- Depth: the later noted in front, as the game (items, enemies, spikes, player, effects).
- Default 1: met: every figure the drawers get is a sprite
- Default 2: met: arena, texts and panel stay the game's own screen
- Default 3: met: the game's order of drawing
- Default 4: met: one calm colour a kind, the figures' own black lines and every checkered dot kept; figures that are mostly one black mass (balls, the two big enemies, the creatures from 0xD4C0 and 0xD700, all frames and shifts) have their inner black dots red and every clear inner dot dark white, the edge black
- Ground: decided cell by cell behind each copy from the screen's colours (paper 0 = black space, else floor): a solid figure's 1-dot ring (up, down, left, right) shows dark white over space, not over floor; lines alone (bursts, sparks, score, a spike block's arms) are black over floor, white over space.
- How: a picture carries the ring as value 3. A piece wholly over one ground goes to the sprites' memory through a table of 256 bytes (3 -> nothing or 3 -> 4; lines 1 -> 4); a piece over both is made in play from the two tables with a mask of its cells, and found again by a note while neither it nor its cells change. A figure that stands as at the last copy over unchanged colours keeps its sprites' bytes.
- Ground watch: the game colours the floor by tiles of 2 x 2 cells only (0x8B63; the spikes 0x89EC), all else with the clear: 121 cells are compared at a copy; a change makes the table anew that tells for each cell which grounds lie near it.
- Time given back: a restore runs at 28 MHz and gives the speed back behind its RET, for the time the hooks take (default build too).
- Parts screen: the game copies the same four rows six times running to pass time (0x86DF-0x86F5); the figures are shown at the first of the six.
- Effects as the game's own dots in the buffer: rejected: they are drawn last, sprites would cover them (367 copies of the recording have a burst across a figure).
- Default 5: met: a figure shows while the game's buffer held it; off at the screen clear and under printed cells
- Design asks: outlines
- See-through effect: no: the drawers OR the picture, so the floor shows between the lines; the build fills the enclosed gaps with the kind's colour and leaves open ones see-through
- Clean scenery: not: the game composes its own buffer and it is kept
- Player figure: not told: the drawers are given its buffer place
- Figure outline: none: the figures have a black edge of their own on coloured floors; over black space a dark white ring of 1 pixel up, down, left, right; option Figure outlines adds the same ring in black over floor
- Game mask: part: picture 0xC480, mask none, 24x16, rows, set, 12 pictures 0x30 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: player: picture 0xC740, mask none, 24x16, rows, set, 24 pictures 0x30 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: player: picture 0xCBC0, mask none, 32x20, rows, set, 12 pictures 0x50 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: player: picture 0xCF80, mask none, 32x24, rows, set, 12 pictures 0x60 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: ball: picture 0xD400, mask none, 24x16, rows, set, 4 pictures 0x30 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: enemy: picture 0xD4C0, mask none, 16x16, rows, set, 21 pictures 0x20 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: big: picture 0xD760, mask none, 24x24, rows, set, 6 pictures 0x48 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: effect: picture 0xD910, mask none, 16x2, rows, set, 2 pictures 0x4 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: effect: picture 0xD918, mask none, 16x4, rows, set, 2 pictures 0x8 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: effect: picture 0xD928, mask none, 16x6, rows, set, 2 pictures 0xC apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: effect: picture 0xD940, mask none, 16x8, rows, set, 2 pictures 0x10 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: effect: picture 0xDC98, mask none, 16x8, rows, set, 4 pictures 0x10 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: effect: picture 0xD960, mask none, 24x10, rows, set, 2 pictures 0x1E apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: effect: picture 0xD99C, mask none, 24x12, rows, set, 2 pictures 0x24 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: effect: picture 0xD9E4, mask none, 24x14, rows, set, 2 pictures 0x2A apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: effect: picture 0xDA38, mask none, 24x16, rows, set, 2 pictures 0x30 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: effect: picture 0xDA98, mask none, 32x18, rows, set, 2 pictures 0x48 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: effect: picture 0xDB28, mask none, 32x20, rows, set, 2 pictures 0x50 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: effect: picture 0xDBC8, mask none, 32x22, rows, set, 2 pictures 0x58 apart: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Game mask: effect: picture 0xDC78, mask none, 16x16, rows, set: ORed into the ring buffer by the drawers (0x91EA, 0x9275, 0x9319); its black edge is the game's own
- Player colour: dark white: the original draws him in black lines alone, the floor's colour between them; it gives him no colour of his own.
- Figure colours: by type: player dark white; enemy, ball, big enemy red; part steel blue (0x4E); spike black and dark white; effects and score lines alone.
- Part colour: dark cyan (0x16) is the very colour of a floor under 13.7 % of the parts' dots over the whole recording (bright magenta 33.9, bright green 11.4, white 11.1, bright cyan 7.8, yellow 10.8, the rest under 10); steel blue is the calm colour that stays clear of all of them, of the player and of the enemies.
- Roles: body 1, inside 2, outline 3 (the ring; over space it takes entry 4), light 5 (clear dots of the black masses); entries 6-15 of each sixteen are free for painting.
- Blitter evaluation: not used: a pass loads at most 20 patterns (2,560 bytes), under 3 % of the 6 frames of a pass at 28 MHz
- New feature: Solid figures in one colour each
- New feature: White edge round figures over black space
- New feature: Figure outlines (option)
- New feature: NXC option: no slowdown in busy scenes, which gets harder
- Busy-screen slowdown fix (option, off): the drawers run at 28 MHz too; the default keeps the original's time (the drawing is left in).
- Pace start: 700-711:0
- Pace keys: Q, A, O, P
- Pace pass: 0xA71D
- Known limit: under a spike block a figure can show on a few dots the block clears outside its middle cells.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Results
- Quick check (2,500 frames): every patched place identical (registers with R, memory, speed); unit cases 2,741 with 4,221 interrupts inside hooks, the same for both options; 41 of 41 planted faults caught.
- The whole recording (177,401 frames) passed with this build.
- Sheet (the recording to frame 112,271, original beside build, looked at): every kind, the parts screen with its line of text over the figures, a falling figure, the score marks, the view behind the last copy before GAME OVER.
- Carried bytes of the game (nexclash.derived): pictures 0; 962 bytes of 56,642 flagged as runs that also stand in the game (hook page).
- JNext, this build beside the plain one: first round, car, balls and the edge looked at. OverSpec: an earlier build of the same day played; this one not run there.
- Hardware: not tested. The option builds (outlines, no slowdown) were built and boot-checked; neither was looked at running in an emulator.

## Pacing measurement
- JNext, the sprite build beside the plain one: 0.9985, worst third 0.9984, slowest stretch 0.9727 (374 updates, 1,409 frames of play, keys from these notes).
- Pace loop: 0xA71C: 0.9820 worked out over the recording: 20291 waits, 20291 with hook work, 2576 end a frame late
- Pace loop: 0x86F7: 0.9626 worked out over the recording: 4224 waits, 4224 with hook work, 720 end a frame late
- Pace loop: 0x8507: 0.9879 worked out over the recording: 3450 waits, 69 with hook work, 8 end a frame late
- Pace loop: 0xA530: 1.0000 worked out over the recording: 400 waits, 4 with hook work, 0 end a frame late (few waits: over the whole loop)
- Most time a hook adds, first 2,500 frames: a copy 30,345 T, a drawer 687 T, a restore 255 T (most give time back).
- Start-up pictures: 2.09 s at 28 MHz, over the aim of 1 s, under the limit of 3 s.

## Dependency investigation
- The buffer is read by the save areas (scenery alone in the build) and by 0x86FA's star pattern (copied after a clear: stars alone).

## Lessons
- [local: at the sheet; cost 1 round; text lines over figures] failed: hiding sprites at the printer alone is not enough where a partial copy (parts screen) leaves printed cells standing: sprite copies of the screen's own cells go in front until a copy brings those cells again.
- [local: at the sheet; cost 1 round; lines of a figure on black space] failed: a figure's black dots take the cell's ink, white over space; one choice for a whole figure (by its middle) loses half of a ring across the floor's edge: choose cell by cell. Seen by eye on the sheet; no check found it, the checker held the same rule.
- [local: at the start-up pictures; cost 2 builds; enclosed gaps by a list of dots] failed: many dithered gaps made the recipe 16 KB; startpics flood() from the edge costs nothing a picture.
- [local: at the drawers; cost 0 runs; a drawer that saves what it covers] worked: its stores made NOP, registers, restores and timing stay the game's.
- [local: at the verifier; cost hours; a fast simulator run with no limit] failed: a build that returns astray never comes back and the check hangs; every run of game code has an instruction limit, and one simulator is kept for all runs (building one costs far more than a run).
- [local: at the unit cases; cost a hung check; words a hook leaves on the game's stack] failed: written below SP before the room was taken, an interrupt pushed over them and the slowdown option crashed. Lower the stack pointer first, then write.
- [local: at the pace; cost 1 rework of the show code; a speed test of the first scene alone] failed: the speed test read 0.9992 while looppace over the whole recording found the parts screen at 0.6017 and the main loop at 0.9443: the copy hook made all figures anew at every copy, on the parts screen six times running. Run looppace over the whole recording before the look is called done.

## Friction
- reuse: [local: the draconus entry, interrupt and recipe scheme] taken over.
- retries: [local: at the hooks; cost 3 rounds; a routine set between a branch and its target]
- retries: [local: at the look; cost 1 rebuild of the show code after the first full check, and samples for the look; a figure over two kinds of ground needs its choice cell by cell]
- environment: [local: at the checks; cost not measured; waiting for a free place on a busy PC]
- hand-rolled: [local: at the verify; cost not measured; the buffer ring and the printed cells in the checker]
- scratch: [none: scratch scripts stay out of the repo]

## Technique use
- [none: no card applied]

## Lesson use
- [none: which lessons were read was not written down]
