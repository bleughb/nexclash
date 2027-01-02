# UFO: Enemy Unknown (1995, TR-DOS disk, 128K)

Techniques: none (no card applied as a recipe: figures as dots of Layer 2, put together at the game's own view copy)

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. The whole recording replayed identical; JNext and OverSpec looked at, menu, map and battle.

## Snapshot and start (0b)
The game stands whole in memory at its question "load from disk (Y/N)?" (PC 0xB5EF, 7FFD 0x14, interrupts off). `auto GAME.trd` makes that state from the disk by itself (docs/sites "disks"), and it is the record's snapshot. A state made in an emulator before differs in 72 bytes of bank 5 (system variables, colours of the text screen) and in A, F, BC, R; the other seven banks are equal. The pace and pictures below were measured on builds from that one: the hooks are the same bytes.
- The recordings are of another release: they start inside a battle. All 13 patched places and all 134 pictures hold the same bytes there and here.
- The start-up's tail runs from the alt ROM (0x3C80; its registers at 0x3CE0): nothing of it is written into the game's memory. In the screen (0x4000) it was read by the tile drawing before anything wrote over it in a recording.
- From the question on, the game reads 25 blocks of 16 KB (encyclopaedia pictures, the ground of every battle, the end picture) and reads and writes one saved game of 1,792 bytes.

## Suitability and coverage (stage 0)
A turn-based battle in a scrolled view of 224 x 128 dots (small view 176 x 96); figures of 16 x 24 dots; two colours in all. The hooked places take 73-79 % of a pass of the original.

## Observations (basis; scope: recordings and the simulator walk)
- Routine 0x8A88: figure plotter. Evidence: 0x8B04 LD (HL),A
- What it draws: a figure, mask and picture byte by turns, OR then XOR into the view buffer.
- 0x6715, 0x6738, 0x6754: tiles, whole, left half, right half; they cut the figures behind them. 0x8D8A: the clean view back. 0x682A, 0x694F: the view to the screen, wide and small.
- The game's own sector code goes through 0x3D2F into the disk ROM: 0x4019 (blocks, 256-byte sectors), 0xAE19 (the saved game).

## Patch plan
- Default 1: met: soldiers, aliens, people, things and blasts are ready pictures on Layer 2
- Default 2: met: tiles, panel, menus and texts stay on the ULA
- Default 3: met: the game's own order, tile by tile
- Default 4: met: one fixed colour a kind: soldier blue, person 1, 3, 6 magenta, person 2, 4, 5 red, things red, blasts a smoke grey; the figures' own black lines
- Default 5: met: the picture changes with the view copy; Layer 2 is off for the map, boxes and other screens
- Design asks: effects, colour differs
- See-through effect: no: the mask blanks what is behind (0x8B03 OR (HL), then 0x8B07 XOR (HL))
- Clean scenery: possible: 0xDB00 in bank 7 holds the view without figures
- Player colour: none: no one player figure but a squad, which the original draws in the ground's two colours; soldiers are blue, because no ground has it
- Chosen: none: no card was applied as a recipe; own design (figures as dots of Layer 2, put together at the game's view copy)
- Blitter evaluation: not used: the pictures are put together by the processor; a character row of the view copy takes 700 T against the original's 7,100 T, and a pass keeps the original's time (0.9917 to 0.9993 on an emulator, 410 passes)
- Figure outline: none: the figures have black lines of their own; the build `_outline` adds one dot round them, off by default
- Figure colours: 16 entries of Layer 2 a kind: 1 lines, 2 inside, 3 outline, 4-15 free for painting
- Colours kept: #B600B6: owner 2026-12-29, "RE wwf, tan and pale blue are good enough - we determined in other games that these variations of colours can add a lot to games"
- Figure plotters: none: 0x8A88 draws them into the buffer 0x4400 in bank 5 (the build leaves them out), which 0x682A and 0x694F copy to the screen that is shown
- New feature: Soldiers, aliens and people in colours of their own
- New feature: Saved games go to the SD card (UFO.TAP)
- New feature: Play goes on after a save
- New feature: No disk prompts: the whole game is in memory
- New feature: The battle view changes without tearing
- Blasts are a smoke grey (0x92), not red: red was weak on the bright red ground of one mission. Compared on the six ground colours met at the recordings' starts (bright red, bright magenta, yellow, white, green, cyan).
- Speed revisit: 2026-12-30, pace 0.9972 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; f not judged: figure colours between the moments (no sprite figure was followed); h not judged: no figure of the original could be told from its scenery at any moment (12 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Registers
Every register, R, the slots and the speed are compared at every hook. The hooks run from page 16 in slot 0 with a stack of their own; no DI: interrupts are off at all 13 places.

## Results
- Later parts: served: sectors 630-1637, all that the game's loader table (blocks 2-26) points to, lie in 32 Next pages and answer its own sector reader; every block through it equals the disk's. The sectors before them are the program, loaded before the start
- Look moment 1: a battle in a park, yellow ground: map, fence, trees, frame, icons and numbers alike; the soldier behind the top tree is blue in the build and cut off by the tree as in the original; two magenta figures, one at the left wall and one on the stepping stones at the top edge, hardly to be seen in the original's black lines.
- Look moment 2: the same view, the small letter under the frame gone on both sides; all three figures at the same places.
- Look moment 3: the same view again; no dot of a figure is left elsewhere, no coloured square on the ground.
- Look moment 4: as moment 3; the four moments show standing figures only, so walking and shots are judged by the replays and the emulator looks, not here.
- Pace start: 200-210:N; 290-300:ENTER
- Pace pass: 0x8E01
- Pace keys: O, P, Q, A
- Pace original: plain: the .z80 has no disk and asks TR-DOS for one at 0x3D2F
- Play state: frame 8230: start 0xACF3: from the world map (its loop 0xACF3) to a battle takes thousands of frames of pointer moves to random targets; the recording starts inside a battle
- Pace on an emulator, the same battle, no keys, pass by pass: 0.9993 (156 passes), 0.9971 (118 passes); small view 0.9917 (136 passes); worst third 0.9805.
- 19 whole recordings replayed beside the original (the same hook code): 0 differences.
- 2,000 frames of one recording and parts of four others: 0 differences (registers, 48 KB of memory, slots, speed, the picture dot by dot).
- Unit cases: every one of the 134 pictures at its four places in a byte over the whole view, scenery in front, views without and with other figures behind one with, the boxes and the map, the cursor over a figure; with and without the outline: 0 differences. Eight planted faults: all caught.
- Blocks 2-26 through the game's own loader equal the disk's; the saved game equals the disk game's; a card that refuses is told by a white border.

## Stage log
- 2026-12-29: plain build (disk from memory, card), figures on Layer 2, the checks in the engine, the disk as an input of `auto`.
- 2026-12-30: on two emulators, through the build's own menus (the pointer put on each button by writing its place into memory, fire by key), plain beside build and outline build: a weapon bought, a battle begun, the world map after leaving it. On one of them: saved ("exit/save"), then loaded at the start question: the money came back.
- 2026-12-30: main merged (disk input), blasts a smoke grey, notes in the runner's forms.
- 2026-12-29: the start-up's tail moved to the alt ROM (the ROM path check passes on all three builds), the figures compared with the original's masks (lookcheck.own).
- 2026-12-30 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
- 2027-01-03 version 1.1: carries the repaired SD save module; no fault of 1.0 repaired; two emulators.

## 1.1 (2027-01-03): SPACE down while the card answers
- Player keys: SD save: the base menu, the last line, the last line of its window, then fire (UFO.TAP)
- Player keys: SD load: Y at the question of the start

The shared SD module waits until SPACE is up when the card has answered (docs/SDSAVE.md, "SPACE still down"). 1.0 had no fault by it: its two entries do not come back through the ROM's SA/LD-RET, and the game's questions do not use SPACE. Its bytes change all the same, the plain build's too.
- Builds: sprites 983d9668, outline 10b758e0, plain dfc82e69; hooks and pictures are 1.0's. Recordings run again 2027-01-03: pass.
- OverSpec under NextZXOS and MAME 0.289 (emulators), all three builds: a weapon bought, the save with fire and SPACE down, a new start, Y and SPACE down: the money (298,500) is back. 1.0 on OverSpec: the same. A battle and the map after it: OverSpec and JNext, sprites and outline build, the keys of 1.0's run. The same keys on MAME run out of step on the map and never reach the battle, so it was not seen there; the plain build's battle was not run. Not yet on a board.

## Lessons
- [local: at the first emulator run; cost 2 runs; a hook in slot 0 that calls a routine which pages] failed: right in the flat model, a crash on the emulator: every unlocked write to 0x7FFD puts the ROM back in slots 0 and 1. Now in nexclash/bankednext.py.
- [local: at the design; cost not measured; one bit a dot in place of a byte] worked: which dots of the view belong to a figure is one bit each, cut bytewise by the tiles; the figures' order stays in a short list, and the Layer 2 picture is put together once a view.
- [local: at the survey; cost 1 stop; a disk game's blocks] worked: the sectors the game reads while it is played fit 32 Next pages as they lie; its own reader is replaced by 58 bytes, no unpacker is needed.
- [local: at the unit cases; cost 5 runs; forced cases on the compiled simulator] failed: a bank changed from Python was not seen by the compiled core; a copy of the machine after the change sees it.
- [local: at the unit cases; cost 3 runs; a planted fault must be where it shows] failed: two faults were missed because the first tiles collected were empty and the cursor stood outside the view.
- [local: at the ROM path check; cost 1 rebuild; a start-up tail in the screen] failed: hidden bytes of the screen are still read by the game; worked: the tail run from the alt ROM (patch.tail_addr = patch.tail_in_rom).

- [local: at the emulator looks; cost 3 runs; a game driven by a pointer] worked: the pointer set by a memory write (map and battle keep their own) and fire by its key reach a battle from the menus on two emulators, at the same frames.
- [local: at the save test; cost 3 runs] failed: the game's "remember game" only keeps a slot in memory; worked: "exit/save" writes the file to the card.
- [local: at the SD save after the release; cost not measured; a game calling 0x04C6 and 0x0562 with its own return] worked: no BREAK can come from the ROM's SA/LD-RET there, so SPACE down did no harm before the shared repair either (docs/kb/lessons/sd-card-quicker-than-a-finger.json).

## Friction
- reuse: [local: the frame of the gauntlet_iii_the_final_quest engine]
- retries: [local: at the start-up; cost 2 runs; the start-up used the stack while it changed slot 5]
- environment: [none: no workaround]
- hand-rolled: [local: at the plain build; cost not measured; a disk could not be a build input, a disk game had a tape loader behind its card, hooks that page had no model] all three are in the toolkit now
- scratch: [none: no script is needed again]

## Technique use
- [none: no card chosen; own design]

## Lesson use
- [none: no shared lesson needed changing]
