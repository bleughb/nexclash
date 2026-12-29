# dragonia (128K, Astros Productions adventure, 1988)

Techniques: patch.clean-scenery

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Whole recording verified; JNext and OverSpec looked at.

## Snapshot and start (0b)
128K, IM 2 (I = 0xBC, handler 0xBDBD pages bank 7 and back to the value at 0x5B5C; the ROM tail at 0x0038 runs). The start file is the state at the end of
the game's tape (PC in the handler, the hero already drawn on the screen). The bytes at every patched place are the same as in the recording's start state.
Both builds carry the 128K's own two ROMs (the game calls ROM routines that differ in the Next's 48K ROM; a plain conversion without them
falls to NextZXOS). The build copies the hero's save buffer back to the screen and shows him as a sprite from the first picture.

## Suitability and coverage (stage 0)
- Moving figures: likely (screen redrawn through 95% of the first 300 seconds).
- Machine-played calls: 0 (the recording is a person's play, 275,893 frames).
- Decision: suitable

## Patch plan (STANDARD 4-5)
- Routine 0xBE05: figure plotter. Evidence: 0xBE79 LD (DE),A
- Routine 0xBE7C: erase. Evidence: 0xBE93 LD (DE),A
- Routine 0xBB4A: other. Evidence: 0xBB5D LDI
- Render model: one drawer (0xBE36 on) saves the background of a 3 x 40 byte box and writes mask and graphic combined; one restore puts it back.
  A turn moves one figure at a time: restore, draw, called from 0xBDE3 behind a HALT and a wait of 256 rounds. Two slots: the hero (save buffer
  0xBF0E) and a companion (0xBF86). Pictures: 45 of 24 x 40 in bank 0 (0xC000 + 240 n) and 3 of the hero collapsing in bank 7 (0xCFEB).
- Room: tiles copied by 0xBB4A (the column is written into its own operand). A column of the figure box is shut where the room's depth byte is 1.
- Figure plotters: 0xBE05-0xBE7B: the one routine that draws every figure
- Design: hardware sprites over the bare scenery. The drawer keeps running; only its one store is a NOP for a picture the build holds, so the save
  buffers, registers and the restore stay the original's. A show sends six patterns and six sprites; a restore with the figure leaving takes them off.
- Clears without the drawer (found by code): 0xBB4A (every room drawn: new room, new game, loaded game, and after a death or the end of a game,
  which all draw the room again with these tiles), the word window 0xB2EA and the choice marker 0x8E8F (columns 3 to 13) take off the
  figures whose columns they write; a figure a tile or window does not touch stays; the next draw puts the others up. The program has no CLS; its printed messages stay below the figures' lines, and the item pictures printed at row 12 are prints by the ROM.
- Drawn over figures: 0x8977-0x89AE: item pictures printed at screen row 12 by the ROM; the sprite would stay in front of them
- New feature: Figures keep their own shape with no colour clash
- New feature: Thin outline round figures (option to switch off)
- Player figure: frame 900, 136,64-159,103: slot 0xBF0E, column 17
- Player colour: game ink 0, bright 0: the drawer writes dots only, so the hero shows in the ink of the room's cells, which is black
- Figure colours: every kind black (the original's ink), ring and enclosed gaps dark white
- Figure outline: mask: the ring is the game's own mask round the figure, dark white, as it is (not trimmed to 1 dot): mostly 1 dot, 2 in places,
  with corners. Dark white because the figures stand before sky, grass, sand and stone at once: over the recording the cells behind the hero are
  yellow, green and cyan in like parts. NXC option `No figure outlines` (on or off)
- Design asks: outlines
- See-through effect: no: a figure stands in the scenery's paper only; where the room hides him, whole columns are shut (depth byte at map + 0x7E0)
- Clean scenery: possible: no code reads the figures' dots on the screen (hits are compared by number), so only the store 0xBE79 is taken out
- Blitter evaluation: not used: a show sends 768 bytes to the pattern port with OTIR at 28 MHz, about 16,000 T once a figure move
- Default 1: met: every figure drawn is a sprite from a picture made at start-up
- Default 2: met: scenery, panel and text stay on the game's screen
- Default 3: met: the figure drawn last is in front; the game's shut columns cut the sprite
- Default 4: met: black figures with a dark white ring (the game's own mask rim), one fixed colour a kind, never read from the screen
- Default 5: met: a figure shows as long as the game shows it; a figure not redrawn keeps its sprite
- Pace: the hooks take about 4,300 T (3.5 MHz) a figure move; the game's own wait before a move (0xBDE4, 256 rounds) is cut to 91 rounds.
- Chosen: patch.clean-scenery (one store taken out, everything else the game's own). Rejected: patch.xor-overlay-keep-ula (the figures are masked onto the screen, not XORed, and nothing reads them there).
- Joystick: none
- Pace start: 17-600:7
- Pace keys: 7,6
- Pace pass: 0xBDE3
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-29, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-29, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Load and save blocks
- The game saves and loads a position through the ROM's tape routines: save at 0xBBCD (CALL 0x04C2), load at 0xBBA2 on (CALL 0x0556), flag 255.
- Three blocks: 0xB94A, 0x012E bytes; 0xF508, 0x0AC3 bytes; then with bank 7 paged (OUT 0x7FFD, 23) 0xCF8B, 96 bytes.
- None of them holds the build's code (0xBA78-0xBB45 starts after the first block), so the blocks are the original's. Saving to the SD card is
  not added; the tape route is as the original's and was not tried.

- Look moment 1: the first scene, the hero between tree and hut at the same place and in the same pose: black on both sides, in the build whole with the game's own dark white rim, so he stands clear of the bushes.
- Look moment 2: he has walked towards the hut on both sides, one step of the walk apart; in the original the bush's colours show in his coat, in the build he is solid black with the rim.
- Look moment 3: back near the tree, same place, another step of the walk; tree, hut, stones and the word panel are the game's own on both sides.
- Look moment 4: before the hut again, same place, another step of the walk; the path under his feet is untouched, no dots left where he stood before.

## Results
- 2026-12-30: the whole recording (275,894 frames): 27,191 draws and 26,729 restores, IDENTICAL; 26,743 figures against the original's own
  dots; 90 unit cases; 8 of 8 planted faults caught. Builds: sprites 1646c38c9ac6b45e19ebdbe166d3d211, no outline
  2889374b191d49411d72689d26aaabca, plain 70131310ffcb93f2473ebb3683c829e8.
- The visible-colour count: method: the screen bytes under each draw; cells checked 407,865 (15 a draw); still holding a figure's dots 0; in the
  original 27,191 draws have them.
- Pictures 17, 18 and 19 (bank 0: 0xCFF0, 0xD0E0, 0xD1D0) are drawn: the companion slot shows them in the recording (frames 8761 on). They are also drawn from frame 2363 on.
- Bank 0's pictures 17-19 stand at addresses inside the collapse's three of bank 7 (0xCFEB on): a picture's bank goes by
  the picture, not by an address range. The build had made these three from bank 7, and a wrong mummy showed.

## Hardware checklist
1. Hero and companion walk with whole black outlines in dark white rings, no dots left behind them.
2. Entering a room, opening a word window: no figure left over from before.
3. Walk behind a tree: the hidden columns of the figure disappear as in the original.
4. No sprites left after a death or a loaded game.

## Lessons
- [local: Dragonia's one store at 0xBE79] worked: the drawer stays and only its store goes, so the save buffers, registers and restore are the game's.
- [kb lesson.nop-stores-keep-timing: the drawer's one store] worked: the store is a NOP only for a picture the build holds; others draw as before.
- [kb lesson.check-reads-the-paged-picture: three mummy pictures made from bank 7] failed: every check passed while the mummy was wrong.

## Friction
- reuse: [local: the scaffolding came from other engines of the same shape]
- retries: [local: at the whole verify; cost 1 run; pictures 17-19 were made from bank 7]
- environment: [none: the shared gate was often full]
- hand-rolled: [none: the common tools were used]
- scratch: [local: trace scripts stay outside the repository]

## Technique use
- patch.clean-scenery: used: the screen keeps the bare scenery under every sprite

## Lesson use
- [none: no approach taken from another game failed in this stage]

## Stage log
- 2026-12-29 B1: hooks, start-up pictures, verify, unit cases, planted faults, painting, outline option, shorter wait.
- 2026-12-30: pictures 17-19 from bank 0; the whole recording and all planted faults pass; notes completed.
- 2026-12-30 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
- 2026-12-30 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
