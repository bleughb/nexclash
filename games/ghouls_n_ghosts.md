# ghouls_n_ghosts (U.S. Gold / Software Creations 1989, 128K, scrolling platform game)

Techniques: patch.preserve-r

## Next session
Stage: engine, unit cases, planted faults, 3,000 frames and seven cuts of the recording done 2026-12-30; the whole recording, the waiting loops' pace over it and a board are open. Inputs: ghouls_n_ghosts.z80, ghouls_n_ghosts.rzx (a person's play of the whole game, 80,802 frames).

## Snapshot and start (0b)
- Snapshot code: the start file is the recording's own state (128K, at the title); its key table at 0xB400 holds 6, 7, 9, 8, 0 (left, right, up, down, fire; the player of the recording set others at the menu).
- 128K, ROM 1 and bank 0 in every pass, IM 2 (handler 0x8A79). Plain .nex: the 128K's own ROMs; the game reads ROM 0x0000-0x03FF for random numbers, so the 48K's would play another game.
- A whole pass runs inside the interrupt handler with interrupts off: 0x829B, 0x8204 (the scenery's strips wipe the figures), 0xBB48, 0xBD9C, the figure list 0xA17D, the logic 0x9173, texts 0x8DD9, and so on to 0x8AC7. 33,700 passes in the recording.

## Suitability and coverage (stage 0)
- Moving figures: yes (the knight, enemies, weapons, bosses of up to 72x56 dots).
- Decision: suitable

## Patch plan (STANDARD 4-5)
- Routine 0xA240: figure plotter. Evidence: 0xA2D7 LD (HL),A
- Routine 0xB595: character printer. Evidence: 0xB59F LD (DE),A
- Routine 0x8204: screen copier. Evidence: 0x84B2 PUSH DE
- Render model: straight on the screen, no buffer. Each pass first redraws the scenery as strips, then the list 0xA17D draws the figures (records at 0xE500, order bytes at 0x80D6) with mask and ink; then texts.
- Design: the two blits (0xA240, 0xA266) are left out for figures; the scenery, platforms and texts stay the game's, dot for dot. A figure's picture becomes patterns at its first draw and is kept for the rest of the game; all sprites change at once at the end of the list.
- Figure plotters: 0xA240-0xAB5F: blits of mask and ink, one for each width
- Drawn over figures: 0xB595-0xB5D6: letters, their cells are cut out of the sprites under them, 0xA240-0xAB5F: platforms drawn later than a figure, cut out dot for dot
- Depth: the game's own list order; the later record in front.
- Pictures: the game makes the shifted and mirrored pictures of a level itself while it plays, in bank 0, and their sizes stand only in the records that draw them. So they cannot be made ready in the file or at the level's start; each is turned into patterns at its first draw (588 in the whole recording), with all its source bytes compared at every later draw.
- Default 1: met: every record but the platforms is a sprite
- Default 2: met: scenery, platforms, texts and panel stay on the ULA
- Default 3: met: the list's order, and what is drawn later over a figure is cut out of it
- Default 4: met: one fixed colour a kind, never read from the screen
- Default 5: met: a figure shows for exactly the passes the game draws it
- Design asks: outlines, colour differs
- See-through effect: no: 0xA2CB masks the ground out and draws ink; the open gaps inside a figure show the ground, its closed dark parts get a dark shade of its colour
- Clean scenery: not: the strips are drawn from the level's map in play
- Player figure: frame 737, 120,88-136,112: record 0xE500, type 1
- Figure outline: shape: 1 pixel up, down, left, right, black (the play area's background); option "No figure outlines"
- Player colour: pale blue; the game has none of his own (he takes the cells' colours)
- Figure colours: by type of the record that is drawn: sixteen kinds, one colour each. A figure that is hit is drawn once more as type 14 with its own picture: it keeps its colour, the smoke after it is tan. The dog and the fly, the statue and the winged man are made of two records each, which share one kind.
- Platforms: types 47, 55, 57, 58, 60, and 61 and 183, which are 60 and 55 in another state with the same pictures.
- Roles: body 1, inside 2, outline 3; entries 4-15 of each sixteen are free for painting.
- Speed: hooks at 28 MHz. The left-out blits' time is waited at the end of the list, behind the sprites' change. Where the hooks took longer than that, the game's logic 0x9173 runs at 28 MHz in that pass and what it saves is paid in; letters over the picture are drawn at 28 MHz, so that a line of text still stands before the beam comes.
- Blitter evaluation: not used: a cached figure needs no upload; a cut one 128 bytes a pattern, 800 T of 3.5 MHz for the most seen in a pass
- New feature: Solid figures over the scenery, no colour clash
- New feature: Figure outlines (option: none)
- Joystick: none: the game reads the port itself (0xB3E3 IN A,(0x1F))
- Pace start: 200-208:0
- Pace keys: 7,9
- Pace pass: 0x8A9C
- Build's own bytes: 0x5C11 (how many sprites are on show: the letters' hook asks it at 3.5 MHz). No code reads or writes 0x5C11-0x5C50. The start-up's tail and registers stand in zeros of the 128K's ROM 1, so 0x5C51-0x5CD0 is not touched.

## Observations (basis; scope: this recording)
- observed: figures 40 dots and wider are drawn on even lines; the game writes that back to 0xAC04, and from 48 dots on to the record's own line too (0xAA81 RES 0,(IY+8)). The hook does the same.
- observed: the blitters loop for ever at sizes the game does not have (unit cases use the 25 it has).
- observed: the logic 0x9173 always comes back (33,700 of 33,700) and uses no port but the key rows and the bank switch.
- observed: below 0x3900 the build's ROM is the 128K's ROM 1 byte for byte (0x004B-0x004C and 0x0B52-0x0B55 differ from the 48K's: 0xB9CD reads the first as random numbers).
- observed: a text that changes is cut out of the sprites one pass late.

## Results
- Simulator, first 3,000 frames: 1,209 passes, every register, memory, R and the sprite layer the same; pace 1.000, worst third 0.999.
- looppace cannot say: the game waits for the interrupt, not at a HALT. The verify counts the frames of every pass instead (a pass begins at an interrupt) and prints the pace over all and of the worst third.
- Seven cuts of 300 to 650 frames (bosses, texts, platforms, the ending): the same, no difference. Each starts with an empty store, so its first passes make all pictures anew: 0.967 to 1.000, thirds down to 0.916.
- Unit cases: 445, with interrupts inside the hook that has them on; 14 of 14 planted faults caught.
- JNext, walking: 48 successive shown frames, 23 changes of the picture: the lit dots of figures and ground together are the plain build's in every frame but for up to 6 dots, where the outline covers tips of grass. Speed (tools/speedtest.py): 0.9992, worst third 0.9983, slowest stretch 0.971 (first pictures of a new enemy).

## Lessons
- [local: at the JNext pictures of successive frames; cost 2 runs; a line of text over the figures flickered after a clean verify] failed: a hook of 340 T at each letter made a line of text lose its race with the beam: it flickered. The register and memory check cannot see that; look at successive frames wherever the game writes behind the figures.
- [local: at the pace step; cost 3 runs; figure lists with platforms or letters ended up to 30,000 T late] worked: when hooks owe time, run a routine of the game's own logic at 28 MHz for that pass and pay in what it saves. Conditions: no sound, no wait, no other way out, measured over the whole recording.
- [local: at the sheets of all kinds; cost 2 runs; a hit enemy, half a dog and two platforms changed colour] worked: a table of which types draw the same picture, over the whole recording, shows at once where a colour by type would flip (hit figures, platforms in another state).
- [local: at the unit cases; cost 3 runs; broad figures on odd lines left the record's line as it was] worked: sizes on odd lines, which no cut showed, brought up that the game corrects its own record.

## Friction
- reuse: [local: hook scheme and check of hero_quest] taken over; picture store, cutter and logic payback are new.
- retries: [local: at the cut from frame 52,700; cost 4 runs; the check never ended] a trial of the game's rest of a pass never ended where the game changes banks: the flat memory of the trial cannot follow.
- environment: [none: nothing of the machine or the tools' set-up stood in the way]
- hand-rolled: [local: at the scroll-step proof; cost 1 script; two JNext runs compared by lit dots in every shown frame] would help every scroller.
- scratch: [local: at the colour sheets; cost 1 script; a list of pictures shared between record types] would help every game with typed records.

## Technique use
- patch.preserve-r: helped: R set to the original's count behind every hook

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-30 A1 and B1: design checked by another session, engine built, plain, sprite and no-outline builds start; unit cases, planted faults, 3,000 frames and seven cuts clean.
