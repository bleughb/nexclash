# Frankie Goes to Hollywood (48K): the rooms and every mini-game

Techniques: none (no card applied: one hook in the place of the game's plotters, one behind its copy to the screen).

## Next session
Stage: first playable build, 2026-12-29, played by the owner on a real Next on 2026-12-30: good; paintable, nothing painted yet. Next: the colour round.

## Snapshot and start (0b)
- 48K tape, no paging. Start state: the game's first instruction behind its loader, 0xEC00 (DI / LD SP,0xDB00 / I = 0xDF, IM 2). `python -m nexclash.frankie_goes_to_hollywood --start TAPE.z80 START.z80` makes it from what tap2sna.py leaves.
- The tail stands at 0x5A80, in the screen's last colour rows: the game writes all of 0x4000-0x5AFF before it reads any of it.
- The printer buffer 0x5B00-0x5BFF holds 216 bytes of the game: a build for the Next's Browser keeps them (`--browser`).
- Interrupt in play: 0x8311. It makes the game's sounds with timed loops (0x83C2).
- Start menu: 1 to 4 choose the controls, 0 starts; keys are asked for with 1. The build adds: a pad's FIRE alone starts with Kempston.

## Patch plan
- Render model: a buffer (dots 0xEE00-0xFFFF, colours from 0xE980), changed rows copied to the screen by 0xC92F. Every figure of the rooms AND of the mini-games goes through 0xC35D (nine callers) into three self-changing OR plotters; the only way in is 0xC3EC.
- Clash: no mask, and the figure's colour goes only into cells whose ink is black. Over the whole recording 31.8 % of the hero's dots, 42.2 % of the bombers', 35.2 % of the shots' show another colour than their own.
- Chosen: the hook at 0xC3EC does the plotter's notes (record, last row) and builds sprites in a hidden half of the 128; the hook at 0xC92F runs the copy and then changes the halves over. Nothing is drawn into the buffer, so the scenery stays whole.
- One hook takes every figure, so no part of the game can be half converted.
- Seen or not: a cell is left out when bit 7 of its map cell is set (that is how windows and panels cut a figure), or when it lies on a window's frame and the figure was drawn before it (0xB5ED). Exact over the recording: 22,073,811 dots, none covered that the rule shows.
- Left to the game: objects of whole cells (0xC80C: saucers, smoke and so on). They cover their cells and set the colour, so they have no clash.
- Hero and cat: a dark edge of 1 dot, no line across the hero's waist (drawn as two figures). No white outlines. The other figures are plain, as they are lines or solid shapes over quiet ground.
- Hero colour: the game's own, by room (0x5E00 from 0x8028), and its flashing. Mostly red, yellow, green, blue or magenta; black in 108 draws of rooms 0x02 and 0x17. Kept.
- Kept pictures: 24 (hero and cat, all in the tables from the start), made when first seen, 8K pages 23 to 25, mapped at 0x0000 only inside the hook.
- Budget: at most 29 sprites a pass, 64 in a half. With fewer than 8 free, or a picture over 60 lines, the game's own plotter draws the figure (never in the recording; unit cases).
- Option: Original see-through (off): the hero and the cat without the dark dots.
- Painting: 13 kinds (hero, cat, bomber, bomb, gun, shots, burst, bird, symbols, cross, heads, sight, talkers), each with body, inside and outline. Body 1 is the game's own colour (the hero's by room), so an unpainted kind stays as it is; 4 to 15 are fixed colours. Outline 0 means none: the hero and the cat are then see-through again.
- Painting: the enclosed dark dots go with the outline; a figure without an outline shows them only in an `inside` colour of its own.
- Painting: a block of its own (`paint`, 625 bytes at 0x3400, with a set-up of 44) is put in only when a paint file needs it, and six places in the hooks are changed to call it. Without one the build has the same bytes as before the painting support.
- Known limit, unpainted: the burst's second picture has a dot at column 11, beyond its own width of 10. At x & 7 = 5 or 6 that dot would show over a covered cell. The recording has the burst at x & 7 = 2 and 4 alone. Painted builds look that cell up.
- New feature: Solid figures, each in a colour of its own
- New feature: Original see-through (option)
- New feature: A pad's FIRE starts the game
- Blitter evaluation: not used: the hooks end before the original's drawing would and wait for the rest, so a quicker upload would only make the wait longer
- Joystick: the game reads Kempston itself; the build adds the start by FIRE

## Dependency investigation
- Who reads a figure's dots back: only the copier (0xC96C, 0xC978). The tile renderer reads 352 of them off the screen in the map game (0x4749) and writes them to rows that are never shown. Measured by a trace of every byte a figure changed, whole recording.
- Registers behind both hooks: all dead. The whole recording ends the same with every one scrambled after each of 192,554 figures and 112,641 copies.
- Memory 0x2000-0x3FFF holds the hooks all the time: the game never runs the ROM there. It reads a few bytes of it: the tile renderer (0xB81A, 0xB824) takes tiles without a picture from ROM addresses, 312 times in the recording. Their 1,258 bytes go to buffer rows 0, 1 and 19 (column 1), never shown; a trace of the whole recording has the copier read none of them. Only the game's plotters read them, on hidden rows, and those do not run in the build.
- The plotters' own reads of 0x0000-0x02DE (rows past the buffer's end) go with them.

## Pacing measurement
- The loop 0x81FE has no wait in it: its speed is the time of its work. Each hook waits until the original's time has passed; the time of what it adds is taken from the next wait.
- Whole recording beside the original: -0.05 % at the memory speed of an emulator, +0.06 % with a board's wait states; per room between -0.77 % and +0.82 %. Measured again on the final hooks.
- Painted, whole recording: every kind in three colours -0.02 %, a black outline round every figure -0.03 % (+0.09 % with wait states; one room +1.05 %).

## Results
- Whole recording, every figure and copy (192,555 and 112,642), in compiled code: game memory, notes and stack the same, no sprite picture wrong, no upload into a shown pattern.
- The engine's own check, whole recording: 33,238 different passes of 110,733, 11,033,962 dots, each picture the one made from the game's data and each dot lit in the original's buffer; 424 unit cases (all 24 kept pictures, the fallbacks, 130 interrupts inside the hooks at two speeds, the pad); every planted fault caught.
- Painted: two paint files over the whole recording in compiled code, no picture wrong, 29 sprites a pass at most; three through the unit cases; one beside the verify at every tenth different pass; six planted faults of their own, all caught.
- OverSpec, from the Next's Browser, beside the original: start menu, first screens, walking, doors, the pad; ten moments inside the mini-games and rooms (air raid, shooting gallery, talking heads, WAR windows, text boxes).
- Hardware: played by the owner on a real Next (KS3) on 2026-12-30: good. No single point of the picture was reported.

## Lessons
- [local: at the full check; cost 1 full run; ROM bytes read as tiles at frame 32,580] failed: the short run (3,000 frames) showed no such read. The ROM-path check is worth a run past the first windows before the full one.
- [local: at the pace; cost 1 rework; edges made at every draw] failed: about 10,000 T a figure, slower than the original's plotter; finished pictures kept in bank memory cost a tenth.
- [local: at the design; cost 1 trace; mini-games with drawing code of their own] worked: a list of callers over the whole recording showed one plotter for all, where the code looked like many.

- [local: at the painting; cost 2 reworks; pictures kept by address alone] failed: bomb, shots and burst share the two blast pictures, so a kept one came back in another kind's colours. The kind is part of the key now. Only the whole recording showed it; unit cases hold it since.
- [local: at the painting; cost 1 rework; cells to look up counted from a figure's width] failed: the burst has a dot beyond its width, and its outline reached a cell that was not looked up. Count from the picture's bytes.

## Friction
- reuse: [local: the shared libraries hlib_speed and hlib_pace taken as they are]
- retries: [local: at the pace; cost 2 rounds; the wait ran at 3.5 MHz first, too coarse]
- environment: [none: nothing cost time]
- hand-rolled: [local: at the verify; cost 1 round; the stock simulator drops writes below 0x4000, rw_simulator does not]
- scratch: [none: scratch scripts stay out of the repo]

## Technique use
- [none: no card applied]

## Lesson use
- [none: which lessons were read was not written down]
