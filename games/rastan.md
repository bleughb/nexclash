# Rastan (Imagine, 1988, 48K) - engine: rastan

The game loads its six rounds in twelve parts from the tape while it is played, and draws every figure as black lines on whatever colour the scenery has: the hero is hard to
find on a wall. The build holds all twelve parts and draws the hero, his weapon, the enemies, shots and things to pick up as hardware sprites, each kind in one colour with a thin
black outline. Everything else is the game's own, its pace too.

Techniques: `patch.pace-limiter`, `patch.restore-speed`

## New features
- New feature: All twelve parts in memory, no tape prompts
- New feature: Enhanced colours: figures in the arcade's, by round
- New feature: Enhanced colours: the title's hero, GAME OVER too
- New feature: A pad works from the title on, its second button jumps
- New feature: Painted scenery: view, panel, figures, from a pack
- New feature: Painted scenery: title, menu and end pages too
- New feature: Painted scenery: enemies walk in four steps

## Next session
Stage: built and verified against the twelve recordings, with the painted scenery and the painted pages outside play; the patch and its picture pack made. Inputs: rastan.z80 (the state after the tape's main program), the tape, rastan01.rzx to rastan12.rzx (one part each).
Start with: the hardware checklist below, on a real Next. Ideas for later rounds are under "Approved defaults".

## Snapshot and start (0b)
- The state after the tape's main program: `tap2sna.py -c machine=48 --start 48360` on the TOSEC .tzx (MD5 ebf9a1a98d77c37113cf9e22128f1fc7), then `python -m nexclash.rastan --start`: PC 0xBCE8 (DI / LD SP,0 / sets up IM 2), interrupts off,
  border 0. The game then loads part A itself, so the state is taken before any part is in memory.
- Tail: 0x6500, in 423 bytes (0x64B7-0x665D) no recording touches; the set-up clears them.
- NEXLOAD writes over 0x5B00-0x5BFF, where the game keeps variables: the build puts it back (`keep_printer_buffer`). Both boots checked.

## The twelve parts
- observed: 0xC10B loads the part whose letter is in (0x5B2D): a short block with the letter, then 13,568 bytes to 0xC300-0xF7FF, no packing. It prints SEARCHING, LOADING and STOP THE TAPE and waits for a key; before part A it also asks for the tape to be
  rewound (0xBF3F). Its only call is at 0xBF4B.
- observed: the game's own loader, fed with the tape's signal on the simulator, puts exactly the tape blocks' bytes there, all twelve.
- Built: banks 16 to 27 hold a part each, from the bank's first byte on, so the patch takes them whole from the player's tape. 0xC10B maps two pages at 0 and copies; no text, no key. 0xBF3D goes past the rewind text always.
- In a part three places are changed after the copy: the word the loader sets too (0xF498), and the tune's two looks at the keys (0xF464, 0xF4C1), which then see a pad's button.
- The original's rule after GAME OVER is kept: four times the game goes on in the same part, then it starts with part A, by itself.

## Suitability and coverage (stage 0)
- Moving figures: yes. One composer (0xA4EB) draws 13 figures, another (0xA264) 8 small objects, into copies of the cells they stand on.
- Decision: suitable.

## Observations (basis; scope: the twelve recordings, 97,755 frames, 22,215 updates)
- observed: the view is a list of 32 by 16 pointers to cells (0xF800, 8 bytes and a colour each), a ring that starts at (0x5B36). Order of an update: small objects, ropes (0xBB57), figures (0xA4EB), copy to the screen (0xABCC), the
  list put back (0xA83E, 0xBCBB, 0xA241). The figures are the last writer before the copy, so no rope, water or portcullis is ever in front of one. Among figures a later slot covers an earlier one: enemies cover the hero.
- observed: 170 different pictures, 1 to 8 cells wide and high, a mask and a picture byte alternating; a second set for the half cell. Each has a rim of paper one dot wide where it meets the background. The types 0x06, 0x0A, 0x10, 0x11 and four pictures
  (0x93B6, 0x95F6, 0x9636, 0x96B6) are nearly all ink.
- observed: at most 12 figures and 6 small objects an update, 52 sprites with their empty and hidden tiles counted; median 12.
- observed: an update takes 3 to 8 frames, mostly 4.
- observed: the game reads the ROM below 0x0600 (0xB20A: looking for a rope with a wrong mask) and R for chance in ten places and in the code of some parts.
- observed: the interrupt routine (0xC0E5) clicks the beeper by a loop of its own length.

## Patch plan (STANDARD 4-5)
- Routine 0xA680: a figure is clipped and placed, every field the collision test reads is set, its composition starts. Hooked: noted instead, unless there is no room.
- Routine 0xA2E6: the same for a small object. Its place in the list keeps its cell, and the record gets that cell, so the game's own restoring changes nothing.
- Routine 0xABCC: screen copier. Evidence: 0xA1E1 calls it once an update. The sprites are made before it, it runs at 28 MHz, the sprites go on with it.
- Chosen: the hooks make the patterns from the game's own pictures in play. patch.pace-limiter, patch.restore-speed.
- The hooks' page (24) is at 0x2000 throughout, Sinclair's ROM below it. Pages 32 to 55: the parts.
- See-through effect: none in the original: the masks clear the background inside a figure.
- Player colour: chosen ink 2, bright 1 and green 5 of 7, the arcade's skin: no paper round him in the recordings is nearer than 37 (Lab; the grey walls). His weapon white; see "Colours by part".
- Colours by part: the arcade has the same enemies in other colours round by round. `part_table` (asm/rastan_hooks.asm) has a row a part, in it the black, the colour and the outline's black of the 16 kinds, RGB333, 1,152 bytes in page 25, the second half of
  the hooks' bank; `part_colours` puts a part's row into the sprites' palette when the part is copied, so also when the game goes back to part A. Where the arcade gives no colour for a kind in a round, the nearest round's stands, the earlier of two.
- Outside play (1.2): the hero with the axe stands on four screens, all drawn by the routine at 9A18: the title, the praise after a castle, the end of the quest, the credits. `h_title` puts his sprites there and then lets the original draw him under them, so that he is never grey for a moment: his skin and the axe in
  the colours of play, every dot the original lights, without the black outline (the ground is black; an outline would take the axe's handle away). At the end of play the last update's sprites stay on over the original's own drawing until the screen is
  cleared: at GAME OVER without the text's cells (columns 10 to 21, rows 8 and 9), and in the fade (BF65) they go down to black with the picture, a step of 7 at a time. The panel's sword is the lives' sign, the same whatever weapon he holds: four cells
  from the darker white to the blade's.
- The original waits for a key twice after the credits (BEE5, BEF0): a held key passes both, a pad's button had to be pressed twice. The jump at BEE8 now goes past the second wait.
- A paint file's colour for a kind holds in every part; what it does not name keeps the arcade's by part.
- Close to the scenery, by Lab distance to the paper round the figure in the recordings: the blade on the white sky of G and I (0, it reads by its black outline) and on the grey walls (18), the horned fighter on the grey wall in F and J (22), the hero's own
  shots on the yellow in C (18), things to pick up in C (33). All others over 37. Left as the arcade has them until the owner decides.
- Player figure: not told: the first two of 13 records are the hero, the third his weapon.
- Figure outline: black, one dot: the rim of paper every picture has. No dot is added round a figure but for small objects.
- Painting (docs/COLOURS.md, the "figures" section): 16 kinds: `hero`, `weapon`, `beast`, `four arms`, `soldier`, `bat`, `wizard`, `horned`, `snake`, `lizard`, `shield`, `boss`, `item`, `burst`, `own shot`, `shot`. A colour each for the
  body (the black lines, and the black dots inside a picture that is nearly all ink; 1), the inside (the coloured part; 2) and the outline (the black dots with a clear dot beside them; 3), or no outline (0). A shot has no body dots. The
  pictures are made in play, so one picture of a kind cannot be painted by itself. No paint file is in use.
- The painting's block (asm/rastan_paint.asm, 92 bytes in two gaps of the hooks' page) is put in by a paint file that leaves an outline out or asks for one; colours alone change only the table. A build without paint has none of it. The pattern table goes by
  two bits a dot, "not clear" and "coloured"; coloured and clear at once never came up, so it is free to mean the outline: no third plane.
- The outline is the picture's own, so it is open where a picture touches the edge of its box (the hero's two halves meet there, a sword goes on): dots added there would draw a line between pictures that belong together.
- Clean scenery: not needed: the scenery has one ink and one paper a cell and no figure writes a colour cell.
- Figure mask: none.
- Blitter evaluation: not used because the hooks have tens of thousands of T to spare in every update at 28 MHz without it, and need no second path for older cores.

## Approved defaults
- Pace: the original's. Everything optional is off at the start (the owner, 2026-12-30): the game comes with the original's own drawing, untouched; "Enhanced colours" is a line of the menu.
- Controls: the game's keys and its three modes; a pad (port 0x1F) always works beside them, from the title on: button 1 starts and strikes, button 2 jumps. G and H together are not a step down, so the menu in play opens.
- Colours: the arcade's, by part (the owner, 2026-12-30). Version 1.0 had one colour a kind, chosen for contrast.
- "Painted scenery" (off at the start): the view, the figures and the panel from a picture pack (.nxb) beside the patch; the pack is read, never copied into the patch. The line says what is wrong when the pack is missing or for another
  build. A part or a page the pack lacks, or whose data is damaged, is shown as without the line; the others are painted. With the line off the pack is not opened and Layer 2 stays off.
- Finer walls and ground on 2 MB, fewer different blocks on 1 MB: a part's pictures take up to 96 pages of 8K on the one, 41 on the other. The player is not asked.
- With the painting on the title, the menu, the pages after a castle and at the end and GAME OVER are painted too (the owner, 2026-12-30: the title and the game's menu are to be improved with it).

## Painted scenery: how it is made
- Layer 2 under the sprites, 256 by 192, 256 colours, two pictures of the view that take turns with the panel between them; the scroll value says which is on show. The view is drawn into the other one out of the level's own map (the painted block by its
  place in the map, half blocks by the view's place), over a backdrop that moves at half speed; no picture is moved by the hardware.
- The change-over waits until the beam is outside the view (NextREG 0x1E and 0x1F), in the time the original takes to copy its screen, which the hooks wait out anyway.
- What the game changes itself is drawn over the level: the cells it writes into its list (stones, platforms, the portcullis: 16 cells) and the ropes that swing (their pieces, from the game's records). Everything else in the list is the level's own at every
  recorded update.
- Figures: by the address of the original's picture, in the original's drawing order: a later one covers an earlier one. Nothing of the scenery is in front of a figure in the original, so nothing is here. A picture without a painting has its kind's one colour.
- Steps: the pack can give a walker's painting four pictures in place of one. Nothing is counted for it: the step comes from what the game has anyway. By its place: the lowest two bits of its column in half cells, taken the other way round when it is turned
  to the left, so that a paw stays where it is while the body goes on. With its legs: an enemy of two records (body, then legs) has the legs' step in the second record's byte 0x0E, 0 to 3, so the arms swing with them. Place, speed and what hits it are the game's own;
  a part whose pages would not hold the steps is packed without them, whole.
- The panel: drawn once, then only what changed (score, lives, round, heart, the six places, the bar's cells); the plate of GAME OVER. Its pictures stay in memory behind the tape's parts.
- The pages outside play (asm/rastan_pages.asm): the title, the page after a castle and the end are whole pictures, the hero in them; his sprites are left out. A page is read when it comes, straight into Layer 2's first picture, 32 KB at most packed into the four pages behind it, so 1 MB is enough; only its colours are kept, for the fade. The original goes on drawing its own page behind it: a page that cannot be read shows that one.
- The title stays on show while the next part is read behind it. The menu's lines are the game's own list in painted letters, the lit one in gold; they are drawn again when another is lit. The texts at the end the same, over the calm sky; the upper half's fade takes the letters alone, and the picture is read again over them for the credits.
- Neither the DMA nor the blitter is used: with 28 MHz and LDIR an update takes 1.01 of the original's time on average and 1.07 at the worst (all 1,115 sampled updates of the recordings, both sets), so there is nothing to gain that would need a newer core.
- Loading: a part's pictures are read when the part is, 0.9 to 1.5 s for the smaller set and 1.4 to 3 s for the finer one, in OverSpec.

## Pacing measurement
- Pace pass: 0xA1ED
- Pace keys: K:4
- OverSpec, three parts, three starts each, 1,500 frames without a key: 3,152 updates in the build, 3,142 in the original: +0.3 %.
- What the original takes to compose a figure was measured by its size in cells and is exact on the simulator: 471 T and 153 a row and 745 a cell, turned pictures 570, 199 and 1,041, half-cell pictures 44 more; the copy 157,558 T. A 48K's waits for
  memory add 1.3 % of an update, counted in.
- The picture of an update goes on at the start of the time the original takes to copy it, all at once; the original needs two frames for it.

## Dependency investigation
- After every update, run on to the same place of the next one, all memory and every register but R are the original's. Left different on purpose, each written before it is read: the composer's copies (0x5D58-0x66E5), its notes of them, the pointers small
  objects save, the ropes' copies of cells (0x5C14-0x5D57) and the pointers they save (a rope over a small object copies it in the original), A'F' after the last small object, DE' after the last copy. The check sets every one of these bytes and registers of
  the build to random values before each update, so a read of one would show.
- Not as the original: a figure whose rows reach map row 255 or beyond has its lower rows drawn at the top of the view there (row and height added in eight bits), here they are cut off; no recorded figure comes below row 253, and the check counts such figures at every update and fails on the first.
- Nothing but the composer and the copier reads the copies; the collision test works with the records.
- 0x5B00 to 0x7FFF: only the start-up code's 168 bytes, cleared. 0x8000 to 0xFFFF: no byte is taken from the game.

## Results
- All twelve recordings, the whole game to its end (97,765 frames, 22,215 updates, 91,102 figures, 3,646 small objects, 27.9 million sprite dots): registers, memory, scenery, colour cells and every sprite dot as they have to be. At most 48 of 64 sprites. The dots
  a sprite has to show are worked out apart from the hooks, from the original's records and pictures in the original's order.
- End of play after every one of them: the screen is the original's, dot for dot, and the last update's sprites stand over it.
- The twelve parts: the game's own loader, fed with the tape's signal, against the tape's blocks: equal, byte for byte. In the build each part arrives as the original loads it.
- Units: figures at any place and size, no room for sprites, interrupts at any instruction, the original's colours, the next game after GAME OVER and after a part (C to C, C to A, C to D, L to A), every key and button, the waits for a key, the 16 kinds' colours in each of the twelve parts; the hero outside play against the dots the original lights, the fade step by step, GAME OVER's cells as the original prints them, the panel, the credits with one press of a key or a button. Behind every hook outside play all registers and flags against the original's own code, on five ways: into a castle, out of one, the end of the quest, the part again, a new game; what differs is proved dead by scrambling it (56 hooks). In play they are compared at every update; the second registers an update leaves otherwise were scrambled in 190 recorded states, three updates each: nothing reads them. 38 of 38 planted faults caught.
- Painted: two paint files (no outlines at all; mixed colours, some kinds without an outline): every colour, every dot of body, inside and outline where it has to be, everything else and the pace the original's. A paint file on the finished .nex gives
  the bytes the builder gives with it, and goes off again.
- Pace on the simulator: +1.15 % over runs of updates, where +1.3 % is the original's wait for memory the simulator leaves out.
- Painted scenery, in the check of this repository, with made-up pictures (the paintings are never here): the build's own reader reads the pack from a simulated card into a 1 MB and a 2 MB Next; the view, the figures, the panel, GAME OVER, the pages
  outside play with their texts, the menu's lit line and every step of the fades, by the game's own code from page to page, against a picture worked out apart from the hooks from the original's memory; a page is not on show before it is whole; memory, registers, pages and speed as the original's; no change while the beam is in the view; no page written that is not the hooks'. Packs that are
  missing, for another build, without the part, the panel, the pages or the finer set, with a part or one page damaged, with a page too long for the reader; the end that cannot be read a second time; the line off with a pack there: what is not there is as in the build without the line. 40 of 40 planted faults caught.
- OverSpec, the patch from the Next's Browser: title, all twelve parts one after another without a tape prompt, GAME OVER in part C and the way back to part A, the four cheats, the colours on and off, G+H in play, keyboard and pad.

## Hardware checklist
Played by the owner on a real Next (KS3) on 2026-12-30, versions 1.4 and 1.5: good. The points below were not reported one by one.
Build: the patch from the NexClash menu.
1. Everything untouched in the menu: the plain original, black figures, the title's hero grey. With Enhanced colours on: the hero, enemies and weapons in their colours, no flicker and no figure left behind while the view scrolls.
2. The pace, the clicks and the tune as in the original.
3. A part's end: the next part without a word about the tape; the same after GAME OVER.
4. G+H in play, each line on and off; the game goes on where it was.
5. The title's hero and his axe in colour; GAME OVER readable over the figures, and the figures fading out with the picture.
6. A pad from the title on: start, all directions, strike, jump with the second button.
7. Painted scenery on, the .nxb beside the patch: the view moves without tears or old rows, the backdrop at half speed; the panel counts; G+H opens over it and goes again. A part's start takes up to 3 seconds more.
8. The painted title: the menu's lit line changes with 1, 2, 3; it stays while a part is read; its fade; GAME OVER on its plate; after a castle the painted page.
9. The same on a Next with 1 MB. Without the .nxb the line is grey and the game starts as without it.
10. Painted scenery on: the lion's paws stay on the ground as it walks, to the left and to the right; the arms of the others swing with their legs, and body and legs stay together.

## Lessons
- [local: this game's 170 pictures all have a paper rim one dot wide of their own, seen when they were rendered at the design] worked: with that rim a black outline needs no added dots. Look at the masks first.
- [local: at the first check of the game's memory after an update; cost 2 runs; ten bytes of chance differed that no LD A,R of the main program explained] failed: the code that comes with a part reads R too. Look for LD A,R in every loaded part, not only in the main program.
- [local: at the unit test of the next game; cost 1 run; with a pad alone the title waited for a key for ever] failed: a tune that ends with any key hangs a player with a pad. Follow each wait to its key read, also in loaded code.
- [local: at the full run; cost 1 run; 4 of 22,215 updates differed in bytes no sample had touched: a weapon across a rope, a new last row of a small object] failed: a list of harmless leftovers made from samples. List them from the code that writes them, and plant random values there instead of only leaving them out.
- [local: at the pace measurement in the emulator; cost 2 attempts; a time exact on the simulator was 1.5 % short there] failed: a 48K's memory waits belong to the original's time. Measure with contention.
- [local: at the first look in OverSpec; cost 1 round; GAME OVER is printed in letters two cells high here] failed: the test for GAME OVER had the text one cell high, as the hook had: both were mine, so it passed. The cells now come from the original's own print on an empty screen.
- [local: at the look at the packed patch; cost not measured; this title stands on black paper, play never does] failed: play's black outline on a black ground takes thin things away, here the axe's handle. On black every lit dot gets the colour.
- [local: at the look at the packed patch, the title frame by frame; cost 1 run; a full check stopped for it] failed: sprites put over a picture the original had just drawn: the hero stood grey for some frames. The sprites first, the drawing under them after.
- [local: at the look at the packed patch; cost not measured; the credits by the pad alone, where no recording gets] failed: two waits for a key in a row look like one to a held key, and are two to a button.
- [local: at the full check; cost 1 run; random figures with their lower edge at row 255, where the castles' maps end] failed: the original adds row and height in eight bits and draws such a figure's lower rows at the top of the view; ours does not. No recorded figure comes below row 253: the check now counts that at every update instead of taking it for granted.
- [local: at the full check; cost not measured; another game's part load had lost a register: nothing was wrong here, but nothing had shown it either] worked: at every hook outside play run the original on with the registers the hook changes scrambled. The same memory, registers and clock at the next update prove them dead, which comparing the memory alone does not.
- [local: at the comparison of the painted build's pictures with a beam in the model; cost not measured; 16 of 48 updates of one part changed the picture while the view was being shown, seen first as eight red dots of a half-changed sprite] failed: a change-over at the right time in the update is not one at the right time of the frame. Look at the beam, and put the beam into the model.
- [local: at the planted faults of the painted check; cost 1 run; a comparison that began at the address it was to stop at compared nothing and passed] failed: an update has to be run to a place inside it first. A planted fault for every case showed it; the check now also fails when nothing was drawn.
- [local: at the first painted menu in the check; cost 1 run; 1, 2, 3 and 0 were garbage while every other text was right] failed: the game's texts hold digits as the numbers 0 to 9, letters as characters; no text painted before had a digit. Print every list a routine will be given before writing it.
- [local: at the old pack beside the new patch, from the Browser; cost 1 run; the menu said ON and the game stayed plain] failed: `fits` changes whenever the codec does (docs/formats/NXB.md): the loader's menu compares `fits`, the codec is read by the game alone.

## Friction
- reuse: [none: the simulator with writable low memory was in sk.py and bankednext.py]
- retries: [local: at the full check; cost 1 full run of 13 minutes; registers after an update and bytes the short run never met differed in three recordings]
- environment: [local: at the stamp; cost 2 full runs; NEXCLASH_NEXT_ROM was not set, so they were stamped without the Next's own ROM and were done again]
- hand-rolled: [local: at the verify; cost 1 script; it runs one failing update again and traces both machines]
- scratch: [none: probes dropped]

## Technique use
- patch.pace-limiter: used
- patch.restore-speed: used

## Lesson use
- [none: no shared lesson changed the design]

## Stage log
- 2026-12-29: engine, checks, patch. Painting support; the builds without paint are the same bytes.
- 2026-12-30: 1.1: the arcade's colours, by part.
- 2026-12-30: 1.2: the figures outside play in colour too: title, the screens between and after the parts, GAME OVER, the fade; the panel's sword. "Enhanced colours" starts off (the owner: "default is no enhancements").
- 2026-12-30: 1.3: the menu line Painted scenery: view, figures and panel from a pack beside the patch; its check with made-up pictures. Tried from the Browser with two loaders (26.12.29 and 26.12.30).
- 2026-12-30: 1.4: the pages outside play painted: title and menu, after a castle, the end and the credits, the plate of GAME OVER. The pack's `fits` is rastan.parts.2 now, its codec @2: the menu line refuses a pack of 1.3. Tried from the Browser with both loaders.
- 2026-12-30: 1.5: steps: a walker's painting can be four pictures, by its place or with its legs. The pack's `fits` is rastan.parts.3 now: the menu line refuses a pack of 1.4.
- 2026-12-30: nexclash/rastan_levels.py: the twelve levels complete from the tape, checked against every view of the recordings (22,000 views, 11.2 million cells).
