# Black Raven (1997, TR-DOS disks, 128K)

Techniques: none (no card applied as a recipe: every figure the game lists becomes sprites at its own view copy)

## Next session
Stage: built. 9,000 frames of the recording with no difference, unit cases, planted faults; seen on two emulators (Stage log). Open: the whole recording, the full counted check, a board.

## Snapshot and start (0b)
The start state is the game's own menu as disk 1 loads it: `auto DISK1.trd` makes it by itself (docs/sites "disks": 128K, ENTER at the disk system's prompt, the first entry of the frame handler 0x4E8B). Three copies of disk 1 give the same state; two copies of disk 2 hold the same 2,038 sectors the game reads.
- The recording starts inside level 2 and stays there (90,901 frames); it holds no disk call and no big battle. All patched places and all 631 pictures hold the same bytes there and in the start state.
- The player copies disk 2 to the card beside the build as BRAVEN2.TRD; saved games go to BRAVSAVE.TRD. Without the disk the game shows its own message.
- 0x7FFD is 0x1E at the start, IM 2. The game shows bank 7's screen; 0x4000-0x7FFF in bank 5 is its code: nothing may be written there but the free places (tail at 0x4100; hooks at 0x4D2C).
- ROM: 0x40C0 (random numbers) reads the whole 48K ROM: the build brings the 128K's ROMs.

## Suitability and coverage (stage 0)
A battle seen from above, 12 x 12 tiles of 16 dots, scrolled in jumps of 16; figures of 16 x 16, 24 x 24 and 16 x 24 dots, fires of 32 x 32; two colours in all. A picture takes 4.3 frames empty, 9.7 with the largest battle.

## Observations (basis; scope: recording, code, simulator)
- Routine 0x54EB: figure plotter. Evidence: 0x50F5 LD (HL),A
- Routine 0x4DAD: screen copier. Evidence: 0x4DBD LDI
- Routine 0x501F: figure plotter. Evidence: 0x51EF LD (HL),A
- Routine 0x669E: scroller. Evidence: 0x66B2 LDI
- 0x5635: the list by lines begins; 0x5652 a unit's draw is back, 0x7544 an effect's, 0x75C4 and 0x75D7 a fire's. 0x5778: the frame round a chosen unit.
- 0x45A9: every scroll step ends here. 0x6A8A: every box. 0x434D: the screen is cleared.
- The list has room for 51 units; 24 effects and 24 fires of two pictures come on top.
- Reads of R: 30 places (the enemy's choices). The hooks keep R.
- Before the levels (the menu) the game waits with interrupts off: a box there brings no frame interrupt behind it.

## Patch plan
- Default 1: met: units, the fallen, effects, fires and the arrow are sprites from pictures made at the start
- Default 2: met: tiles, fog, panel, boxes, texts and the frames round chosen units stay on the ULA
- Default 3: met: the game's own order: the fallen, units by line, effects, fires, the arrow on top
- Default 4: met: one fixed colour a side: people blue, kungs red and tan, creatures green, the fallen grey, effects brown and orange
- Default 5: met: the list changes in the frame interrupt behind the view copy; off for the map, cleared screens and under boxes
- Design asks: effects, outlines, colour differs
- See-through effect: no: the mask blanks what is behind; a few effect dots with the mask alone turn a dot over and are drawn as lines
- Clean scenery: possible: 0xA000 (bank 2) holds the view, the figures are drawn into a spare page
- Player colour: none: no one player figure but an army; each side has a colour by the unit's type (IX+4), not by who plays it
- Chosen: none: no card was applied as a recipe; own design
- Blitter evaluation: not used: patterns are made at the start; a picture uploads 0 to 86 of them, 610 T each
- Figure outline: shape: the art's own ring of field colour, one dot; it takes the level's field colour (0x79D6) unless it is painted; the option leaves it out
- Figure colours: 16 palette entries a kind: 1 line, 2 fill, 3 ring, 4-15 free for painting
- Figure plotters: 0x54EB-0x55A4, 0x501F-0x53B0
- Drawn over figures: 0x61B9-0x61EF: fog tiles, by the map's bit 7: the patterns are cut there
- Drawn over figures: 0x6A8A-0x6ACE: boxes: the patterns are cut there, with the shadow in the menu
- Drawn over figures: 0x5747-0x577E: frames round chosen units: they lie behind the figures here (about 0.02 % of the figures' dots)
- New feature: Soldiers of each side in their own colours
- New feature: Saved games go to the SD card (BRAVSAVE.TRD)
- New feature: No disk prompts: disk 2 on the SD card (BRAVEN2.TRD)
- New feature: Scrolling without tearing
- Options: "No figure outlines"; "Faster big battles" (off by default): the draws into the spare page are left out.

## How it is built
- The original's draw runs on, into a spare page: time and R stay as they are. Its caller tells what it is.
- Sprites 0-125 in two tables, a hidden one is filled and shown by the interrupt; sprite 127 is the arrow. Patterns are kept as long as a table uses them.
- Too many figures: the needed sprites are counted first (0x5635); the farthest units stay in the game's own drawing, never an effect or a fire.
- Time given back: the hooks take 9,700 T a picture, 1,270 T a cell, 610 T a pattern; as many lines of the view copy run at 28 MHz (460 T a line), and from 60 cells on the draws too.
- A scroll step: the new list first, then the move from line 192 on at 28 MHz; the interrupt 56 lines later shows the list.
- The pictures are made at the start by code of the engine's own (`make`), 1.2 seconds; the build holds none.

## Registers
All registers with R, I, IFF, the banks, slots and speed are compared at the end of every picture, scroll step and interrupt. The hooks run in page 16 in slot 5 with stacks of their own; no DI. Left out: two bytes in which the drawer, and two in which the music, keep SP (one address deeper here); F's two undocumented flags behind an LDIR over the place marker.

## Results
- 9,000 frames: 1,211 pictures, 95 scroll steps, 3,295 whole interrupts: 0 differences, dot by dot against the original's screen.
- Unit cases: every type of unit in every direction and state, the fallen, every effect, 628 of 629 pictures (the last one is in no table), battles up to 124 sprites, eight scroll directions, boxes in a level and in the menu: 0 differences, also without outlines and with the faster option. 10 planted faults: all caught.
- Pace on an emulator, whole passes of the level, no keys: 8.694 frames a pass against 8.762 of the plain build: 1.008. In the simulator (28 MHz as 6.5 times 3.5) made-up battles of 40 to 93 units: 0.99 to 1.13; a scroll step takes 0.67 of the original's time (on an emulator 3 frames against 2 to 4).
- Waiting loops (looppace, 3,000 frames): cannot say: the game runs free, no loop that waits for a frame has a hook's work in it but the scroll step.
- Every file the game can ask for, by its own routine from disk and card: 51 cases, the same bytes; two saved games written and read back.
- On an emulator, 150 shown frames while scrolling right, down and up: each equal to a picture of the original, dot for dot (but for a unit's step).

## Limits
- More than 126 new patterns in one picture (99 cells that all change) are written while the old ones show: one wrong frame. Only in made-up battles.
- Effect 13 is a turning cross with hooked arms, as the original draws it.

## Stage log
- 2026-12-29: disk 1 as start, disk 2 and saved games on the card (toolkit: diskcard), the plain build played on an emulator: a level loaded, saved, restored after a restart.
- 2026-12-30: figures, checks, options; menu, level, boxes and scrolling looked at on two emulators; on one a level begun, saved, and restored after a restart (about 10 seconds, as the plain build).

## Lessons
- [local: at the start-up; cost 2 runs; the shared picture maker needs 3.65 s for 631 pictures] worked: a maker of its own that takes eight dots at a time: 1.2 s, no recipe in the build.
- [local: at the first emulator run; cost 2 runs; the menu waits with interrupts off] failed: a list shown by the interrupt never came; worked: the hook asks LD A,I and shows it itself.
- [local: at the scrolling; cost 2 runs; a move right behind the frame interrupt] failed: upwards, one line at the top was late; worked: the move starts when the beam leaves the view.
- [local: at the verify; cost 1 run; a hook that comes back by JP] failed: the arrow's second hook left its page in slot 5; worked: a way back put on the stack.
- [local: at the pace; cost 1 run; the search for a free pattern took a third of the hooks' time in big battles] worked: CPIR, and once nothing is free it is not looked for again in that picture.

## Friction
- reuse: [local: the frame of the ufo_enemy_unknown engine and verify]
- retries: [local: at the R constants; cost 3 runs; found by a script that measures each way out]
- environment: [none: no workaround]
- hand-rolled: [local: at the plain build; cost not measured; a disk read and written in play] in the toolkit now: nexclash/diskcard.py
- scratch: [none: no script is needed again]

## Technique use
- [none: no card chosen; own design]

## Lesson use
- [none: no shared lesson needed changing]
