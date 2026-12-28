# Gauntlet III: The Final Quest (128K, isometric dungeon game for one or two players, eight worlds from tape)

Techniques: `patch.restore-speed`, `patch.display-atomic-switch`, `patch.pace-limiter`

## Next session
Stage: B2 passed 2026-12-28 (beta). Next: a test on a board; B3 is optional. Inputs: gauntlet_iii_start.z80 (start state of the introduction's recording), the U.S. Gold tape, eight machine recordings (one a world). Hooks: asm/gauntlet_iii_the_final_quest_hooks.asm; engine and verifier: nexclash/gauntlet_iii_the_final_quest.py. Next: the counted check, the second emulator, a world change, a test on a board.

## Structure (read in code, proved by the replay)
- A pass is one run of the interrupt routine (IM 2, 0x8080), interrupts off, 4 frames as a rule: heroes turned round (0x8720), the view buffer 0xF000 copied to screen lines 0-127 (0x8EE9), the map drawn into the buffer anew (0x8B90), the figures over it (0x88F2), then movement. Music is called four times between them.
- Plotters: 0x8AA3 (24 x 32), 0x8A9B (24 x 24), 0x8B22 (16 x 16): HL picture (ink byte, mask byte), B line (signed), C column, IX object. Bit 0 of the object's flags (IX+9): the scenery mask at 0x680C / 0x6824 / 0x683C (3 bytes a line) stays in front.
- Types: 5 bytes each at 0x7D00: 0-21 first hero, 22-43 second, 44-47 burst, 48-52 magic, treasure, two drinks, arrow; 53 up are written by the level loader 0x906E from the level's list in bank 3 (0x70FE: eight worlds, five levels each). The groups of all forty lists fill their picture data exactly.
- The map: words at 0x61AC up, its address table from 0x6100 (0x9136); position in 0x8CA6 (column) and 0x8CA8 (line); the routine that draws from it is 0x8B90.
- Tape: the front end's loader 0x9322 (blocks 1-7), the game's 0x8086 (four blocks a world, 'A' up). Eight heroes of 4,352 bytes in blocks 3-5.

## Patch plan
- Chosen: Layer 2, not sprites: up to 20 figures of 24 x 32, cut dot by dot by the scenery. Rejected: patch.preserve-r (no LD A,R was run in the recordings read).
- Routine 0x8AA3: figure plotter. Evidence: 0x8ACA LD (HL),A
- Routine 0x8A9B: figure plotter. Evidence: 0x8ACA LD (HL),A
- Routine 0x8B22: figure plotter. Evidence: 0x8B49 LD (HL),A
- Figure plotters: none: every figure is drawn into the buffer at 0xF000, which 0x8EE9 copies to the screen
- Open call 28722 -> 36585 (0x7032 -> 0x8EE9): none. role unknown to the survey (6280960 pixel / 0 attribute bytes); machine search: 991965 frames from 8 starts, nearest code run 6 bytes away at 28728. Disposition: entry: `0x702F CALL 0x8B90` then `0x7032 CALL 0x8EE9`: the view copy, hooked at its own entry (local.copy.view 0x8EE9); it takes no arguments from the caller.
- Open call 36380 -> 36511 (0x8E1C -> 0x8E9F): none. role unknown to the survey (952 pixel / 119 attribute bytes); machine search: 991965 frames from 8 starts, nearest code run 5 bytes away at 36375. Disposition: entry: `0x8E1B LD A,(HL)` / `0x8E1C CALL 0x8E9F`: the character printer, hooked at its own entry (local.char.print 0x8E9F) with A, B and C as every other caller sets them.
- Blitter evaluation: not used: ready pictures go to Layer 2 by CPU; on the model of the Next, 1,001 frames of world 2, a figure costs 3,484 T for the original's 3,541 and a copy 57,944 for 57,987
- Default 1: not covered: only by the runner's test: the three plotters are hooked at their entries, but the tape brings that code after the start, so the sites table holds them as values, not as places. The verify covers it: the three plotters are hooked at their entries and every type of all eight worlds has a picture; world 1, 1,501 frames: 1,068 figures, identical (whole recordings: see Not proven; figures at column 240 and beyond show nothing, as the game's own plotter runs there)
- Default 2: met: the map and its scenery stay the game's own drawing in the buffer; a figure's scenery mask keeps the front in front
- Default 3: met: figures are laid on Layer 2 in the game's own order
- Default 4: met: one fixed colour a type, chosen at build time; none is read from the screen
- Default 5: met: figures go with the next copy after the map was drawn without them (boxes, tables, level changes); a character printed over the view takes the dots in its cell away
- Design, a pass: the plotter hooks put the ready coloured picture on a hidden Layer 2 picture, in the game's own order; the buffer keeps the bare map. With the next copy the two pictures change places; the copy runs at 28 MHz and stays ahead of the beam (the original's is overtaken at line 68 and tears there). The picture now hidden is cleared behind the copy; then the original's time is waited out.
- Design check: list: every type of all eight worlds has a picture and a colour; the forty level lists and the eight heroes are compared in the unit cases.
- Design check: keys: the front end's own menus, unchanged (1 two players, 2 define controls, 0 choose players).
- Design check: start: the title, with the front end in memory; every later block comes from the Next's pages.
- Design check: exits: figures go with the next copy after the map was drawn without them (boxes, tables, level changes); a character printed over the view takes the dots in its cell away.
- See-through effect: no: masks blank the figure's body.
- Player colour: dark white: he has no colour of his own (one attribute for scenery and figures); with a black line, readable on cyan, yellow, red and blue papers (sheet of eight worlds looked at).
- Figure outline: shape: 1 pixel, up / down / left / right, black. NXC option `No figure outlines`, off.
- Figure colours: by type: heroes dark white; shots, arrows and bursts bright white; magic bright magenta; treasure dark yellow; drinks bright red and dark cyan; every monster one calm colour of the Spectrum's own (a bright one where no calm one stands apart), chosen once, never read from the screen.
- Paint names: RECOLOUR (heroes, hero_shot, arrow, magic, treasure, drink, drink_2, burst: body, inside, line are palette entries of their own). Monsters and things of the levels are named by the profile's `level_kinds`; single dots by page and place.
- Figures at column 240 and beyond show nothing: only their time, flag and registers are kept (the original draws in columns of the buffer nobody sees).
- Small pieces: 0x7F00-0x7FFF at run time. They lie at 0x8100 in the tape's block 6: the game's start (0x8245) changes 0x7F00-0x8000, its interrupt table of 0x80, with 0x8100-0x8200, once, and only if 0x7F00 still holds 0x80.
- Strayed walkers: monsters with their routine at 0xC79B-0xC7ED (bank 3) take their type from 0xCFA7 + 3 x D + E + 4; 0xC7A3 leaves D and E alone when the figure is still marked as covered (it stood just out of view), so E is the map's height in tiles: 30 changes nothing, 20 gives type + 13, 12 type + 33. In 24 of the 40 levels that is another monster's picture or a type of a level before. The build shows the walker's own first picture. NXC option `Original monster flicker`, off.
- Start-up tail: 128 bytes at 0x745E (zeros in the start state, never read before written in the introduction's and the eight worlds' recordings; block 6 is loaded over them). At 0x7D00, used before, lie the heroes' types, which block 6 brings and the game only reads.
- Figures without a sprite: a pass is one view copy; shown is each figure with a dot of its own left in the original's picture, have is each whose dots Layer 2 holds. The planted fault `heroes without pictures` makes the count fail.
- The original hangs after a late "Game over": 0xD5EB jumps to 0x6F00, which the game's own map marking (0x8454 / 0x845E) and 0xD955 had written over in earlier worlds; it runs into the 128K's ROM 0 and loops at 0x5C83 (world 8 recording, frame 35030). ROM 0 is not brought: record `rom_paths_known`.
- Next pages: hooks 24, lists 25, Layer 2 26-34, pictures and packed blocks 35-95: a Next with 1 MB is full.
- New feature: All eight worlds load at once, no tape
- New feature: No tearing of the view while it scrolls
- New feature: Monsters keep their own picture when they come back
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; f not judged: figure colours between the moments (no sprite figure was followed); h not judged: no figure of the original could be told from its scenery at any moment (no comparable moment with a sprite): look for filled gaps in the pictures; 4 moments, pace 1.02 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.02 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## The plain build
- gauntlet_iii_start.nex is the original game with only the delivery of the tape's blocks from memory (both loaders, the disk prompt skip): its own drawing, screen and pace; no drawing, copy, figure, wiping or timing hook, no start-up. In the game's block only the world loader's CALL, the disk prompt and the 15 bytes of the loader's piece differ from the tape. Loading takes no tape time.
- Comparisons take this file as the original: the .z80 has no worlds and waits in the ROM's tape loader (0x05E9) on a black screen.
- Pace original: plain: the .z80 waits for its world in the ROM tape loader at 0x05E9
- Look moment 1: forest path: the warrior is light grey with a black edge on the bridge, the jar cyan at the bushes, no railing through his legs.
- Look moment 2: the same place: wood, path and trees dot for dot the original's, nothing left behind a figure.
- Look moment 3: the same: the lives count and the panel run as in the original.
- Look moment 4: the same: figures stand at the original's places, solid, no holes, no colour squares.
- Controls: 6 left, 7 right, 8 down, 9 up, 0 fire (the game's menu, 2 Define Controls, 4 Interface 2 right; also offered: keyboard, Kempston, Interface 2 left, cursor)

## Pacing measurement
- Model of the Next, world 1, 4,001 frames: a copy 58,158 T for the original's 57,987; a figure 5,586 for 5,636; a pass at any hook at most 541 T early or 638 T late.
- Pace start: 300-306:2; 450-456:4; 600-606:3; 750-756:0; 1000-1006:SPACE; 1200-1206:ENTER
- Pace pass: 0x88F2
- Text over the view (a level's message, 119 characters once) costs 575 T a character more than the original: about one frame a message.
- A map drawn a second time with no copy between (up to 32 unseen figures to wipe, 17,600 T): the game's own map runs at 28 MHz then, and its 92,811 T (91,536 at a tile's first line) are waited out with the wiping inside. What a message's letters owe is not taken from the next copy any more (it was 6,470 T early).
- All eight recordings whole (in stretches of 9,300 frames): 0 faults; a pass at any hook at most 951 T early, 1,608 T late (several figures of a few lines at the edge of the view in a row; the next large one makes it good). Limit 1,750 T (0.5 ms), everywhere, no exception; 1,500 before the letters' time was counted (then 1,464 at most). The model's pace is 1.00.

## Dependency investigation
- Only the plotters and the copy read the buffer 0xF000 (2,500 frames of world 2 with every reader marked).

## Not proven
- A board, a second emulator, a world change in play, two players.
- What the build does on a Next at that same late "Game over" (the same bytes are damaged, another ROM lies under them).

## Stage log
- 2026-12-27 B1: hooks, engine, eight worlds from memory; unit cases pass, 13 of 13 planted faults caught.
- 2026-12-28: the two lateness causes found; bounded rule in the check, with a unit case and a planted longer delay.
- 2026-12-28: the bounded rule is gone: the second map and narrow figures are in time. Strayed walkers. First run in an emulator from the title: the game stood still (our pieces lay in the interrupt table's bytes) and the Warrior's first nine pictures were wiped by our start-up; both cured, each with a check.
- 2026-12-28: a tall plain figure waited 65 T longer than the original, so 32 in a row passed the limit: OWE_TALL 84 to 83. The walker unit case gave a 16-line thing the size of a walker, a pair no level loader writes (state tables: size fits picture); the case now takes the size from the picture.
- 2026-12-28: after that change: worlds 1, 3, 7, 8 (4,000 frames each) identical with all unit cases and planted faults; started from the title into world 1 in an emulator. The other worlds and the whole recordings are to be run again. MD5: sprites a3b5c95c76685654891951be90393b89, no outline 6a00fa5fe69381523ceb6e1e1ddce922, stray dd113b3b1765d59082d6215e9bf1fbd3.
- 2026-12-28: unit cases of worlds 2, 6 and 4. A message's letters left the hooks rounds to make good, which the check read as early; it now counts them. Figure times booked anew (tall, cut off at the top, turned round); over the made-up cases of all eight worlds 2,020 to 3,047 T early and 1,219 late became 1,115 to 1,274 early and 1,253 late. The check's machine no longer shows an interrupt it never takes (the level hook's read of the interrupt state). MD5: sprites 35a6e0e95a14100526488613bf0eccf6, no outline d82cfe7462667952ebe6a4cb5d801c92, stray 06185ae6207dc2e0d41e5f28da7e7528.
- 2026-12-28: the start-up tail moved from 0x7D00 to 0x745E (the game reads 0x7D00); the ROM 0 run in world 8 found to be the original's own crash after "Game over" and named in the record; figures without a sprite counted. MD5: sprites da6e3da20c270bfc7ecc63928c728580, no outline c59ffdc3a4559bcecdf9d729b5cb0eff, stray c6912fb51eaf8fa87a0a780cfc2ce6af.

- 2026-12-28: plain build added (MD5 f404220b37464ab15e26741f361b14fa): loader cases, two planted faults caught, world 1 played in an emulator.

## Lessons
- [local: the tail lay in bytes the game loads and only reads] failed: "unused while the front end runs" said nothing about the game; one observation of all recordings over 0x5B00-0xBFFF gave the places that are free.
- [local: a ROM run near a recording's end] worked: the screens before it and the writers of the jumped-to bytes showed the original's own crash, not play.
- [local: the picture data of a level equals the sum of its groups] worked: comparing the two for all forty levels showed that the loader's two steps add up, before any replay did.
- [local: this game keeps a 3-byte front mask a line for each figure] worked: a mask test without branches (SBC A,A / CPL / AND (HL)) takes the same time for hidden and shown dots, so the wait can be reckoned.
- [local: ink and mask swapped in the model] failed: the first model read mask before ink; the original's own buffer, compared after every plot, showed it at once.
- [local: the build had only been checked from states in play] failed: two faults of the way from the title (an interrupt table under our pieces, a page of pictures wiped) passed every replay; the first emulator run showed both, so that run belongs before the long replays.
- [local: a picture address no table held] worked: the write of the object's type, caught by address, led to a table read behind its end; computing that index for all forty levels showed every place of its kind.
- [local: work nobody sees, with no time of its own in the original] worked: the next piece of the game's own work runs fast and pays for it; no rule in the check has to excuse it.
- [local: late passes read hook by hook in windows of frames] worked: it named the map drawn twice without a copy, which the totals over 10,568 passes hid.
- [local: a limit passed only by many figures of one kind in a row] worked: the lateness printed figure by figure showed a fixed overshoot each, a wait to shorten and no work to speed up.
- [local: early figures came from debt left by letters the check did not count] worked: printing the hooks' debt beside each figure showed it; retuning the waits alone had only moved the fault to the next world.
- [local: one wait number for plain and turned figures] failed: every retune for one kind made the other late or early; each kind's own extra time, measured one figure at a time from no debt, ended it.

## Technique use
- patch.restore-speed: used
- patch.display-atomic-switch: used
- patch.pace-limiter: used

## Lesson use
- [none: the design and one finished Layer 2 engine were read instead of the lesson cards]

## Friction
- reuse: [local: the machine model, picture model and pair of the newest Layer 2 engine were copied and changed; a shared module would save each new engine about 300 lines]
- retries: [repair: the B1 check runs `auto` without `--tape`; an engine that needs a tape must take the reference folder's by itself] 1 counted attempt at B1; [local: ink and mask swapped once in the model, the level loader's two steps read wrongly once; both shown by the first replay]
- environment: [none: no workaround]
- hand-rolled: [local: a ZX0 packer in plain Python (310 KB in 0.3 s, to 49 percent), because the toolkit's packer is an outside program]
- scratch: [local: the front end run on with the tape answered from the file, from the title into the first world; not kept]
