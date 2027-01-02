# Hero Quest (128K, Gremlin Graphics 1991: isometric dungeon board game)

Techniques: patch.preserve-r, patch.display-atomic-switch

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Whole recording verified (34,032 frames); JNext and OverSpec looked at.

## Snapshot and start (0b)
128K, interrupt mode 2. The build starts from a snapshot made where the game's tape finishes loading (`python -m nexclash.tape2snap`). The recording runs another release: 59 code bytes of 0x6B8B-0xAA6C and 6 bytes of the bank 6 load block differ; the bytes at the patched places and of the figure pictures are the same. At 0xFDE0 the start file reads the Kempston port where the recording's release reads a mouse.
- Recording proof: 344/388 chunks of the file the recording's release came from are in the recording's start RAM
- Pace start: 200-206:SPACE; 350-356:SPACE; 500-505:X; 600-606:SPACE; 800-806:SPACE; 1100-1106:SPACE; 1500-1506:SPACE
- Pace keys: X, Z, O
- Pace pass: 0x8D2B
- Pace loop: 0x6E51: 0.9999 worked out over the recording: 4122 waits, 4083 with hook work, 1 end a frame late
- Pace loop: 0x6F5D: 1.0000 worked out over the recording: 683 waits, 683 with hook work, 0 end a frame late
- Pace loop: 0x7353: 0.9992 worked out over the recording: 421 waits, 421 with hook work, 1 end a frame late
- Pace loop: 0x7891: 1.0000 worked out over the recording: 153 waits, 153 with hook work, 0 end a frame late
- Pace loop: 0x78DA: 1.0000 worked out over the recording: 79 waits, 79 with hook work, 0 end a frame late
- Pace loop: 0x802F: 1.0000 worked out over the recording: 19 waits, 19 with hook work, 0 end a frame late (few waits: over the whole loop)
- Pace loop: 0x8D9B: 0.9989 worked out over the recording: 462 waits, 462 with hook work, 1 end a frame late
- Pace loop: 0x9C45: 1.0000 worked out over the recording: 131 waits, 61 with hook work, 0 end a frame late
- Pace loop: 0x9D3D: 1.0000 worked out over the recording: 10 waits, 10 with hook work, 0 end a frame late (few waits: over the whole loop)
- Pace loop: 0x9D7B: 0.9972 worked out over the recording: 11290 waits, 63 with hook work, 2 end a frame late
- Register changed on purpose: 0x8D2B IX, HL, BC: when the hooks owe time they have already copied the first lines of the view; the game's own copy goes on at 0x8D35 behind them
- Colours kept: #916DDA: owner 2026-12-29, "RE wwf, tan and pale blue are good enough - we determined in other games that these variations of colours can add a lot to games"
- The keys lead through: play game, the wizard's spells, the elf's spells, the quest list, the quest's text, the room, the dice. The start-up pictures take 2.46 s, so the first key is late.

## Suitability and coverage (stage 0)
Moving figures: yes. Heroes, monsters and a pointer in one isometric room at a time; turn based. The game draws the room into a buffer (0xE700-0xFCFF, 32 x 176), draws the records back to front on it (0x6A8E, 14 of 18 bytes, order table 0xFD00), copies the buffer to the screen (0x8D2B) and puts the background back (0xA8E9). One paper a room, ink black.

- Open call 24930 -> 36139 (0x6162 -> 0x8D2B): the copy, hooked at its entry. Disposition: entry: `0x6162 CALL 0x8D2B`
- Open call 29650 -> 39215 (0x73D2 -> 0x992F): a redraw that ends in the hooked copy (0x9932 JP 0x8D2B). Disposition: entry: `0x73D2 CALL 0x992F`
- Open call 31565 -> 39215 (0x7B4D -> 0x992F): the same redraw from another caller. Disposition: entry: `0x7B4D CALL 0x992F`

## Observations (basis; scope: this recording)
- observed: a record's picture is one plane, 3 bytes a line (bank 0, table 0xC23C: width, lines, address); the game's mask is table 0x6800 indexed by the shifted byte: it clears the dots further than 2 from the drawing.
- observed: figures and free-standing furniture stand in the same record list; 56 pictures of heroes and monsters; table entries 8-15 repeat entry 7; entries 2 and 7 are never drawn.
- observed: 0xA568 jumps to a record's drawer through the table at 0xA578 (0xA5F0 shifted, 0xA6A3, 0xA6C4, 0xA712, 0xA75B), mask drawers through 0xA926; the pointer is record 0xAA6D, drawn at 0xA584.
- observed: at most 5 figures in one pass; 9,873 figure draws in 34,032 frames.
- observed: the game reads R (0x9577, 0x9BE9).
- inferred: other quests copy a furniture piece to 0x6900 (table 0x88C8); this recording never draws one.
- unknown: what LOAD OTHER loads: 0x6529-0x6568 waits for a key, loads 1,024 bytes to 0x4000 and jumps to 0x4015.

## Patch plan (STANDARD 4-5)
- Design asks: outlines, colour differs
- Clean scenery: possible: the build leaves the figures out of the buffer, so the room behind them is as built
- Routine 0x8D2B: screen copier. Evidence: 0x8D3F LDI
- Routine 0xA568: figure plotter. Evidence: 0xA66F LD (HL),A
- Routine 0xA6A3: back buffer writer. Evidence: 0xA6AD LD (HL),A
- Routine 0xA6C4: back buffer writer. Evidence: 0xA6DD LD (HL),A
- Routine 0xA584: back buffer writer. Evidence: 0xA5CC LD (HL),A
- Routine 0x9C61: erase. Evidence: 0x9C6C LDIR
- Figure plotters: none: the drawers at 0xA578's table write the view buffer 0xE700, which 0x8D2B copies to the screen
- Figure buffer: 0xE700-0xFCFF: drawn by 0xA568-0xA6FD, copied by 0x8D2B-0x8DF8: the view holds the room and furniture without the figures at the copy, they are sprites
- Masks: the game's table 0x6800 made from the shifted byte; no mask plane in the pictures
- Scenery in front: furniture and boxes drawn after a figure cut its sprite with the game's own mask (and the figure behind another is cut the same way), so nothing hidden by the original shows
- Draws: at a record's drawing (0xA568) a figure is noted and left out, furniture is drawn as ever and noted; at the copy each figure gets six patterns, less what was drawn after it covers.
- Design: ready-made pictures, made at start from the player's own game by a recipe (startpics); 20 sets of six patterns (ten on show, ten being made); a set stays while its picture and what covers it are the same. A Copper list changes all sprites below the picture (WAIT line 192, attributes, a number in NR 0x7F, HALT); a hide goes at once when the beam is outside the figures' lines.
- Pointer: a sprite only where it meets a figure's box; elsewhere the game draws it (over the frame's icons it takes the cells' colours).
- Chosen: patch.display-atomic-switch (all sprites of a pass change in one go). Rejected: patch.clean-scenery (the game already builds the room in a buffer; no map of its own is needed).
- Blitter evaluation: not used because patterns go out by the CPU (OUTINB at 28 MHz), 768 bytes a new or newly cut figure and nothing for one that stays; over the whole recording 421 of 6,193 copies upload, 69 bytes a copy in the mean, 1,009 in a copy that uploads, 3,840 at worst, so a DMA run would save little.
- Default 1: met: every hero and monster drawn in the recording is a sprite (6,529 sprite layers compared dot for dot; 0 of 5,013 passes left a figure without its sprite); all 56 pictures in the unit cases
- Default 2: met: room, furniture, text, map and frame stay on the screen
- Default 3: met: the game's own depth order; later figures, furniture, boxes and the picture panel cut the figure behind
- Default 4: met: one fixed colour a kind, none read from the screen
- Default 5: met: a sprite is shown while its figure is in the buffer; hidden at a screen clear, a whole picture, the menu and an attribute blank
- Player colour: game ink 0, bright 0: the heroes are drawn in the room's black ink, and their lines stay black; the body fill, which in the original is the room's paper, is one colour a hero (Figure colours)
- Figure outline: shape: 1 dot up, down, left, right, in the room's paper colour, stored in the patterns; NXC option `No figure outlines` (patterns only)
- Look moment 1: the first room on both sides, the hero in the far corner: in the original black lines on the white wall, in the build the same lines with a violet body and sword; walls, floor, frame and panel alike (the panel's dice number differs: 4 and 5).
- Look moment 2: the same room and hero, violet and whole, the open gap between the legs shows the floor on both sides.
- Look moment 3: the same scene again, the hero at the same place on both sides, one figure, nothing left on the wall beside him.
- Look moment 4: as moment 3; no second hero, no coloured square around him, frame and panel the game's own.
- Figure colours: by type: one fixed colour a kind for the body, the drawing's lines black, a halo beyond the ring see-through. RGB: Sigmar 146,109,219; Grugni 109,146,255; Ladril 219,73,73; Zoltan 73,182,73; monsters 0-7 146,182,109; 182,109,73; 182,109,73; 73,109,182; 219,182,146; 146,146,182; 182,146,109; 146,146,182 (numbered by picture table entry; names not proven). The axe's blade of monster 3 (picture 0xE1D3) is grey 182,182,182, an entry of its own.
- Body and gaps: what a 3 x 3 square reaches from outside without crossing the drawing is outside. What the room shows through inside the lines is a table picture by picture (all 56, judged by eye): air between limbs, between head and sword, staff and robe, under a crest, under a raised heel, in an armpit; a leg, a blade and a staff (two lines with body between) stay body. A place that reaches the outside without crossing a line is air, unless it is a hand, a shin or a hip drawn without an edge line. Single dots in a thigh's shading are body; the few that belong to a gap stand in the table. No outline dot lies in an open place. The game's mask says nothing here: it covers narrow places whole. Two slits under a shield (pictures 0xD3DB, 0xD4FB) stay body.
- Palettes: body, lines and outline are entries of their own per kind (12 of 16 free for paint files); the hooks write only the outline entry (the room's colour), switched off by a data byte.
- See-through effect: no: 0xA6AD writes the figure into the buffer over the room through the game's mask; nothing is drawn to show the room through a figure
- Player figure: frame 1304, 172,91-195,130: record 0 at 0x6A8E (picture 0xCEE3, 40 lines), a hero standing in the room
- List emptied at 0xA53F, 0xA8E9, 0x9C61, 0x9C8B, 0x9C16, 0x9CB7; shown at the copy 0x8D2B
- Hide: attribute blank, screen and buffer clears, a whole picture, the menu; under a frozen list (0xA98F = 1) boxes cut the sprites
- Sprites: 6 a figure and 1 for the pointer; at most 31 in the recording, 61 at the engine's limit of 10 figures (one more is drawn by the game)
- Effects: none beyond the figures above.
- New feature: Solid figures in one colour each
- New feature: Thin figure outlines (option: No figure outlines)
- New feature: saves go to the SD card (SIGMAR-1.TAP and so on)
- Routine lines: none
- Joystick: none: the start file reads Kempston itself at 0xFDE0 (not tried)
- Load and save blocks: the player's blocks 0x65E0 (13 bytes), 0x65ED (13) and 0x665E (26) hold nothing of the build; the listed 0x665E-0xBEDD is no tape call (0x644D jumps to 0x64E6, which flips 10 bytes).
- Memory: entries and the wait in the 128K's ROM 1 keypad code (alt ROM image, 0x3900-0x3CE0), the start-up tail in that ROM's zeros, hooks in Next page 26, pictures from page 28; of the game's memory only 17 patched places and dead stack bytes.
- Pace: each hook counts its own time and the time of the drawing left out; the copy waits out what is left, and when the hooks owe time it copies the screen copy's first lines itself at 28 MHz (at most 120 lines).
- Registers: R is the original's behind every hook. After a record's drawing is left out, A, F, DE, IX and the alternate set differ; the code loads them before reading them (the loop at 0xA550 and 0xA553; 0x6E6A goes to 0xA584). 265 times over the recording those registers were filled with other values: the game's code gave the same memory and the same time up to the end of the copy.
- Painting: a paint file alone (no assembling) gave Sigmar other body, line and outline entries, took every other outline away and coloured single rows of dots; the file size and all game banks stayed. `recolour` tells the two builds apart by their own pictures and gives each back; unit case and planted fault.
- Start-up: 56 pictures, 337 patterns, made in 2.46 s at 28 MHz (limit 3, aim 1; no cheap saving found in the recipe).
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-29, pace 1.0000 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-29, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-29, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## SD save
From 1.2, the sprite builds; the plain build keeps the tape.

- The game's tape code: 0x6513 (DI, SCF, CALL 0x04C6) and 0x651D (to JP 0x0562). A save is two blocks without headers: 13 bytes at 0x65ED (flag 0x30: the hero's name and number) and his 26 bytes (flag 0x31). A load reads the 13 bytes to 0x65E0 and tries the next until name and number are the ones the menu stands on; it looks at SPACE only when a load fails. A quest tape is 1,024 bytes to 0x4000 (flag 0x32, the menu's LOAD OTHER); the game never saves one.
- A load from the card gets the newest block of its flag and length, so with one file a second hero saved would be handed out for the first one, for ever. Each hero, by name and number, has a file of his own: SIGMAR-1.TAP, GRUGNI-2.TAP, LADRIL-3.TAP, ZOLTAN-4.TAP, with NAME PLAYER's letters (BD____-1.TAP). A quest tape's block is looked for in HEROQST.TAP. The file holds the game's own tape blocks.
- `card_sv` / `card_ld` (asm/hero_quest_hooks.asm, in the ROM's keypad code) write the file's name into the module's page before each call; the shared module is as it is (nexclash/sdengine.py).
- A hero the card does not have, or a name never saved, goes on to the tape, as the original: SPACE gives up.
- Bank 6 holds a second copy of the tape code (0xE56B: CALL 0x04C6), left by the tape's loading; nothing calls it. A call from it would reach the card like any ROM call.
- Proof on the card model (`card_cases`, IM 2): the game's own code saves two heroes, loads each, saves one again, renames one, asks for one never saved; a quest block loads. Planted: a save that does not name its file.
- Proof under NextZXOS (OverSpec, 2026-12-30): saved at the game's menu, NextZXOS started again, loaded: the 13 bytes are back; a renamed hero made BD____-1.TAP; a hero never saved waited for the tape and SPACE led back, as did LOAD OTHER. Not yet on a board.
- The build as the engine alone writes it starts with DivMMC automap on, and the card is never reached then: only finished builds (the converter's last step) save.

## results
Whole recording (34,032 frames) against the original from the same states: PASSED; 6,529 sprite layers dot for dot; 9,873 figures against the original's own dots; no black dot the original lacks; 568 unit cases; 19 of 19 planted faults caught; all three builds boot in the simulator.

## pacing measurement
1.001 of the original over 4,044 passes, worst third 1.001 (simulator, whole recording). Loop by loop (each waiting place on its own, hook passes only) the lowest is 0x9D7B with 0.997, then 0x8D9B with 0.999. Speed test in JNext, the notes' keys: 1.0000, worst third 0.9999 (484 updates in 1,468 frames of play; the hero stands and the pointer moves).

## dependency investigation
The figures are written into the view buffer alone and the next pass builds it again (0xA8E9 puts the background back); no figure dot is read back. The game reads R, which every hook keeps. ROM: 0x9592 reads ROM 1 as noise for a sparkle, the three call sites into the keypad code among it (0x1349, 0x1B7D, 0x1BF4); the build holds ROM 1's own bytes there and the hooks in the keypad code, which the game never runs. The ROM path check names these 11 bytes because it compares a build without the keypad code with the 48K ROM; the record lists them as known.

## Design changes
- Sprites were first written as soon as the copy was done: at a blink the beam was inside the figure and half of it showed. Now a Copper list changes them below the picture. Earlier sign: the check counted changes with the beam in a figure.
- A rear figure's lines stood inside the front figure's mask ring and showed as black dots: the front figures' masks now clear the rear sprites, as the game's mask does in the buffer.
- The pointer was a sprite everywhere: over the frame's icons it was black with a ring of floor colour. It is a sprite only over a figure.

## 1.4 (2027-01-03): SPACE down while the card answers
- Player keys: SD save: CREATE CHARACTER, a hero, X to SAVE, SPACE, then SPACE at the prompt (SIGMAR-1.TAP and so on)
- Player keys: SD load: CREATE CHARACTER, a hero, X to LOAD, then SPACE

The shared SD module waits until SPACE is up when the card has answered (docs/SDSAVE.md, "SPACE still down"). 1.2 (1.3 is a number of the published patch) did not: SPACE pressed again during a load opened NAME PLAYER after it. No save was lost: the game calls the ROM behind SA/LD-RET (0x04C6, 0x0562), so no BREAK, and its prompt waits until the key is let go.
- Builds: sprites 723f1253, no outlines 9cb85400; hooks, pictures and pace are those of 1.2. Recordings run again 2027-01-03: pass.
- OverSpec under NextZXOS and MAME 0.289 (emulators), both builds: SIGMAR saved and loaded after a new start with SPACE down again while the card answered: 47 bytes, the 13 bytes back; then PLAY GAME, The Maze, Sigmar as a sprite. Not yet on a board.

## Lessons
- [kb lesson.copper-sprite-list-without-interrupts] worked: sprites changed by a Copper list below the picture cured half figures at a blink.
- [kb lesson.pace-averages-hide-scene-types] failed: a mean of 1.002 over all passes hid two loops at 0.937 and 0.899; measure every waiting loop.
- [kb lesson.hook-times-itself-past-255-lines] failed: the hook counted its own time in 8 bits of lines; a pass of 256 lines or more was waited out twice.
- [local: at the simulator model; cost not measured; the end of every hook ran at 3.5 MHz] failed: the model lost about 170 T a hook until the hooks' own constants were measured again.
- [local: at the unit cases and the dot check; cost not measured; pictures alone, without the game's mask] failed: a rear figure's lines stood in a front figure's mask ring; only the composed pass showed them.
- [local: at the pace work; cost not measured; no room left to wait] worked: the copy's first lines, done by the hook at 28 MHz, pay the time the hooks owe.

- [local: at the pictures; cost not measured; the game's mask and a size rule decided what is see-through] failed: narrow slots beside weapons and between legs stayed filled and bent thighs opened; judge every closed place of every picture enlarged and keep the answers as a table.
- [local: at the SD save; cost not measured; more than one saved hero of the same block length] failed: a load takes the newest block of its flag and length, so with one file for all a second hero would be handed out for the first; a file per hero, named from the name in memory, keeps them apart.
- [local: at the SD save; cost not measured; an engine that sets stub_extra itself] failed: set after `sdengine.install` it throws away the card's own start-up copy; set it before, or change only its own first bytes afterwards.
- [local: at the SD save after the release; cost not measured; a game whose fire key SPACE also answers the card prompt] failed: a card answers so soon that SPACE pressed again is read by the game's next menu; only a test with the key down while the card answers shows it (docs/kb/lessons/sd-card-quicker-than-a-finger.json).

## Friction
- reuse: [none: the shared loader, recipe and hook library served]
- retries: [local: at engine build; cost not measured; the sprites' timing and the pace constants each needed a second round]
- environment: [none: no harness or git workaround needed]
- hand-rolled: [local: at pace; cost not measured; the pace listener cannot hear a verify that replays by designsim.walk, so its meter was driven by hand]
- scratch: [none: kept outside the checkout]

## Technique use
- patch.preserve-r: used: every way out sets R from the original's own count
- patch.display-atomic-switch: used: all sprites of a pass change at once, by the Copper

## Lesson use
- lesson.copper-sprite-list-without-interrupts: used: the list and its done number; here the game's interrupts are on and the list is one WAIT below the picture
- lesson.pace-averages-hide-scene-types: used: every waiting loop measured on its own

## 1.1 (2026-12-30): the open places of every figure
1.0 opened only see-through patches of the game's mask of 6 dots or more in the lower part: slots beside weapons and between shins stayed filled, and some bent legs were see-through (owner). Art only: the hooks, the memory use and the pace are 1.0's; the pictures made at start-up follow the table.

## 1.2 (2026-12-30): saves go to the SD card
The player's saves go to the SD card ("SD save" above). Art, hooks and pace are 1.1's: the pictures made at start-up are the same.

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-29 design checked on the recording (depth order, cuts, look).
- 2026-12-30 engine built: hooks, pictures made at start-up, outline option, verify, unit cases, planted faults, painting.
- 2026-12-30 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
- 2026-12-30 version 1.1: figures drawn again from the table; whole recording verified; JNext and OverSpec looked at.
- 2026-12-30 version 1.2: saves go to the SD card.
- 2027-01-03 version 1.4: SPACE down while the card answers opens nothing; saves as in 1.3; two emulators.
