# Black Raven (1997, TR-DOS disks, 128K)

Techniques: none (no card applied as a recipe: every figure the game lists becomes sprites at its own view copy)

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. 

## Snapshot and start (0b)
The start state is the game's own menu as disk 1 loads it: `auto DISK1.trd` makes it by itself (docs/sites "disks": 128K, ENTER at the disk system's prompt, the first entry of the frame handler 0x4E8B). Three copies of disk 1 give the same state; two copies of disk 2 hold the same 2,038 sectors the game reads.
- Controls: Q up, A down, O left, P right, SPACE, M or B fire (read from the code: the key table at 0x409F that 0x405F reads at the start; no person confirmed them). The same routine reads a Kempston joystick (port 0x1F) instead when 0x79B1 is set, and 0x42B1 a Kempston mouse when 0x79B2 is set; both bytes are 0 at the start.
- Mouse: the game has a Kempston mouse reader of its own at 0x42B1, used when 0x79B2 is set (0x79B1 is the joystick's); no menu of the game offers it here. For a later mouse option.
- Pace start: 100-105:1
- Pace keys: SPACE/6:90
- Pace pass: 0x6E47
- Play state: frame 5600: start 0x501F: every level is loaded from disk 2, which the start snapshot does not hold
- The level's main loop begins at 0x6E47, one picture a pass. No key reaches it from the menu without disk 2: in the simulator SPACE, 1, 1 lead to the box that asks for disk 2 and its drive, and no level comes. The start-up is judged by 0x501F, the figure plotter of the menu's own battle (about once a frame there; the menu's whole picture, 0x693C, comes every 8.1 frames, just too rare for that test). Key 1 does nothing on the menu.
- The recording starts inside level 2 and stays there (90,901 frames); it holds no disk call and no big battle. All patched places and all 631 pictures hold the same bytes there and in the start state.
- The player copies disk 2 to the card beside the build as BRAVEN2.TRD; saved games go to BRAVSAVE.TRD. Without the disk the game shows its own message.
- 0x7FFD is 0x1E at the start, IM 2. The game shows bank 7's screen; 0x4000-0x7FFF in bank 5 is its code: nothing may be written there but the free places (hooks at 0x4D2C).
- ROM: 0x40C0 (random numbers) reads the whole ROM, one byte after the other: the build brings the 128K's ROMs. The start-up's tail and registers stand in ROM 1's 105 zeros (0x3C97-0x3CFF); the game's first instruction leads to `first`, which writes the zeros back.
- 0x7651 (unpacked when it runs, frame 14412) sums 0x4050-0x764F; 0x6F53 jumps whatever the sum is, and the sum is gone two instructions later. No start-up byte stands there now.

## Suitability and coverage (stage 0)
A battle seen from above, 12 x 12 tiles of 16 dots, scrolled in jumps of 16; figures of 16 x 16, 24 x 24 and 16 x 24 dots, fires of 32 x 32; two colours in all. A picture takes 4.3 frames empty, 9.7 with the largest battle.

## Observations (basis; scope: recording, code, simulator)
- Routine 0x54EB: figure plotter. Evidence: 0x50F5 LD (HL),A
- Routine 0x4DAD: screen copier. Evidence: 0x4DBD LDI
- Routine 0x501F: figure plotter. Evidence: 0x51EF LD (HL),A
- Routine 0x669E: scroller. Evidence: 0x66B2 LDI
- The arrow has three pictures: 0x4F2B, 0x4F3B (over a unit), 0x4F4B (an order at a target: 34 draws in the recording).
- A scroll step draws the frames round chosen units and buildings a second time (0x53B2 from 0x5778, 0x57BD) behind the units' draw: until the next whole picture they lie over the figures.
- 0x4337 notes a bank at 0x4001, then pages it: an interrupt between the two finds the old bank paged and leaves the new one.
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
- Figure outline: shape: the art's own ring of field colour, one dot; it takes the field's colour from the screen (a cell no box covers) unless it is painted; the option leaves it out
- Look moment 1: frame 300: the walker at the lower left in the same place and pose, solid pale blue with dark blue lines; one man in his box by the trees; the other has stepped down from his, where the original's still stands: each goes by the game's own chance. House, path, trees and rocks the same.
- Look moment 2: frame 600: two men by the trees, one in a box, both solid blue; the original's two stand in their boxes; the ground the same.
- Look moment 3: frame 900: two walkers among the trees as in the original, a few steps further on, solid blue, no square round them; one of them is close beside a tree and both are whole.
- Look moment 4: frame 1200: a walker on the path below the house, solid blue over the stones, no stones showing through him; the original has two there, the build's second man is still by the trees.
- Colours kept: #0024B6, #91B6FF, #912400, #DA916D, #244800, #91B6B6, #48486D, #B6B6B6, #6D4800, #FFB66D: owner 2026-12-31, "only muted / pastel single colours are acceptable for monochrome / low colour games to help differntiate the sprites"
- Why that rule fits here: the original draws every soldier in the field's one ink; each side has one muted colour, light for the body and dark for its lines.
- Figure colours: 16 palette entries a kind: 1 line, 2 fill, 3 ring, 4-15 free for painting
- Figure plotters: 0x54EB-0x55A4, 0x501F-0x53B0: the units' entry and the dot code write the buffer 0xA000 (0x4DAD copies it to the screen); by 0x501F the arrow is written straight to the screen at 0xC000 too
- Drawn over figures: 0x61B9-0x61EF: fog tiles, by the map's bit 7: the patterns are cut there
- Drawn over figures: 0x6A8A-0x6ACE: boxes: the patterns are cut there, with the shadow in the menu
- Drawn over figures: 0x5747-0x577E: frames round chosen units: they lie behind the figures here (about 0.02 % of the figures' dots)
- New feature: Soldiers of each side in their own colours
- New feature: Saved games go to the SD card (BRAVSAVE.TRD)
- New feature: No disk prompts: disk 2 on the SD card (BRAVEN2.TRD)
- New feature: Scrolling without tearing
- Options: "No figure outlines"; "Faster big battles" (off by default): the draws into the spare page are left out.
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; e not judged: not comparable at frame 900 (build frame 908): the game takes its figures' places from its timing and the two pictures are in different states (the original shows figures the build has no sprite on, and the other way round): a sprite left behind cannot be told there; compare the pictures; g not judged: 1 figure(s) on attribute cells unlike those round them, as the original has them, at every moment (first frame 300 (build frame 298), cell (29, 5)): the figure's own square, or scenery? Look; h not judged: the gaps of 4 of 6 figure(s), never told from the scenery in the sprite's place and pose (first frame 300 (build frame 298) at (64, 50)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## How it is built
- The original's draw runs on, into a spare page: time and R stay as they are. Its caller tells what it is.
- Sprites 0-124 in two tables, a hidden one is filled and shown by the interrupt; sprite 127 is the arrow, patterns 125-127 its pictures. Patterns are kept as long as a table uses them.
- More patterns needed than places free: up to 60 wait (page 19) for the interrupt that shows the list; there those for sprites in the view's top 64 lines go first, the others while the beam is on its way to them.
- Too many figures: the needed sprites are counted first (0x5635); the farthest units stay in the game's own drawing, never an effect or a fire.
- Time given back: the hooks take 9,700 T a picture, 1,270 T a cell, 610 T a pattern; as many lines of the view copy run at 28 MHz (460 T a line), and from 60 cells on the draws too.
- A scroll step: the new list first, then the move from line 192 on at 28 MHz; the interrupt 56 lines later shows the list.
- The pictures are made at the start by code of the engine's own (`make`), 1.2 seconds; the build holds none.

## Registers
All registers with R, I, IFF, the banks, slots and speed are compared at the end of every picture, scroll step and interrupt. The hooks run in page 16 in slot 5 with stacks of their own; no DI. Left out: two bytes in which the drawer, and two in which the music, keep SP (one address deeper here); F's two undocumented flags behind an LDIR over the place marker.

- Register changed on purpose: 0x4DAD B, DE, HL: the first lines of the view are copied at 28 MHz before the game's own loop at 0x4DB5 goes on with the rest (B = the lines left, HL and DE at the first of them; measured there: B 0x90 and HL 0xA0C0 against 0xC0 and 0xA000).

## Results
- Frames 1-9,000, 28,000-40,000 and 62,000-72,000: 4,072 pictures, 954 scroll steps, 12,630 whole interrupts: 0 differences, dot by dot against the original's screen.
- ROM: every byte the game reads or runs in 43,000 frames (the start-up's old place among them, from 41,775 on) is as recorded.
- Unit cases: every type of unit in every direction and state, the fallen, every effect, 628 of 629 pictures (the last one is in no table), battles up to 125 sprites, eight scroll directions, boxes in a level and in the menu: 0 differences, also without outlines and with the faster option. 10 planted faults: all caught.
- The recording's frames where an earlier build differed (12385, 12389, 33053, 33057, 33469-33475, 43780, 53480, 69120, 69905, 74213, with 30 to 60 frames round each, every interrupt compared): 0 differences.
- Pace on an emulator, whole passes of the level, no keys: 8.694 frames a pass against 8.762 of the plain build: 1.008. In the simulator (28 MHz as 6.5 times 3.5) made-up battles of 40 to 93 units: 0.99 to 1.13; a scroll step takes 0.67 of the original's time (on an emulator 3 frames against 2 to 4).
- Waiting loops (looppace, the whole recording): 0x5F67 and 0x67BF wait with hook work and no wait ends late; the third, at 0xFCD0, has no hook work (1.0000).
- Pace loop: 0x5F67: 1.0000 worked out over the recording: 108 waits, 108 with hook work, 0 end a frame late
- Pace loop: 0x67BF: 1.2169 worked out over the recording: 2476 waits, 2177 with hook work, 0 end a frame late
- Every file the game can ask for, by its own routine from disk and card: 51 cases, the same bytes; two saved games written and read back.
- On an emulator, 150 shown frames while scrolling right, down and up: each equal to a picture of the original, dot for dot (but for a unit's step).

## Limits
- More than 60 patterns that find no free place in one picture would be written while the old ones show: one wrong frame. Never in the recording; the made-up battles (up to 120 sprites that all change) come to 55, each there at least 16 lines before the beam (28 MHz as 6.5 times 3.5).
- Effect 13 is a turning cross with hooked arms, as the original draws it.

## Stage log
- 2026-12-29: disk 1 as start, disk 2 and saved games on the card (toolkit: diskcard), the plain build played on an emulator: a level loaded, saved, restored after a restart.
- 2026-12-30: figures, checks, options; menu, level, boxes and scrolling looked at on two emulators; on one a level begun, saved, and restored after a restart (about 10 seconds, as the plain build).
- 2026-12-31 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.

## Lessons
- [local: at the look before the upload; cost 1 rebuild; green rings in the menu's yellow battle] failed: the ring's colour came from the level's own note, which the menu leaves at another level's, and the verify never compared it; worked: read from the screen, and the verify compares it with the cells of the view.
- [local: at the start-up; cost 2 runs; the shared picture maker needs 3.65 s for 631 pictures] worked: a maker of its own that takes eight dots at a time: 1.2 s, no recipe in the build.
- [local: at the first emulator run; cost 2 runs; the menu waits with interrupts off] failed: a list shown by the interrupt never came; worked: the hook asks LD A,I and shows it itself.
- [local: at the scrolling; cost 2 runs; a move right behind the frame interrupt] failed: upwards, one line at the top was late; worked: the move starts when the beam leaves the view.
- [local: at the verify; cost 1 run; a hook that comes back by JP] failed: the arrow's second hook left its page in slot 5; worked: a way back put on the stack.
- [local: at the whole recording; cost 1 run; the arrow's third picture is drawn 34 times in 90,901 frames] failed: two pictures taken from what 9,000 frames showed; worked: every write to the picture's pointer looked up in the code of all banks.
- [local: at the whole recording; cost 1 run; an interrupt between the game's note of a bank and its OUT] failed: the interrupt's hook gave the bank back that it had found, not the one the game's own interrupt had paged; worked: back to the bank found only when the interrupt came into a hook.
- [local: at the whole recording; cost 1 run; frames drawn over figures in a scroll step] failed: a check that knew a frame's black dots but not its white ones; worked: the original's own routine drawn on black and on white gives the frame's dots, and only those may differ.
- [local: at the ROM check; cost 1 run; random numbers that read the whole ROM] failed: the start-up's bytes in game memory that a sum reads, and a ROM check that looked before the game's first instruction had cleaned up; worked: all start-up bytes in the ROM's own zeros, emptied by that instruction, the check begun behind it.
- [local: at the unit cases; cost 2 runs; more new patterns than free places] failed: patterns cut at fog or the panel were written at once into places still shown; worked: they wait for the interrupt too, sorted into high up and low down, each checked against the beam.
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
