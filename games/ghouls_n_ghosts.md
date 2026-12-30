# ghouls_n_ghosts (U.S. Gold / Software Creations 1989, 128K, scrolling platform game)

Techniques: patch.preserve-r

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. The whole recording replayed identical; JNext and OverSpec looked at, menu, level, a hit and a death.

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
- Routine 0x8204: screen copier. Evidence: 0x83DB LDIR
- Chosen: patch.preserve-r
- Open call 35608 -> 46572 (0x8B18 -> 0xB5EC): machine-played. A cell printer of the panel and cards (role not named by the survey). Disposition: fallback: not patched, the game draws it as ever.
- Open call 47609 -> 46571 (0xB9F9 -> 0xB5EB): the same printer's other entry. Disposition: fallback: not patched, the game draws it as ever.
- Render model: straight on the screen, no buffer. Each pass first redraws the scenery as strips, then the list 0xA17D draws the figures (records at 0xE500, order bytes at 0x80D6) with mask and ink; then texts.
- Design: the two blits (0xA240, 0xA266) are left out for figures; the scenery, platforms and texts stay the game's, dot for dot. A figure's picture becomes patterns at its first draw and is kept for the rest of the game; all sprites change at once at the end of the list.
- Figure plotters: 0xA240-0xAB5F: blits of mask and ink, one for each width
- Drawn over figures: 0xB595-0xB5D6: letters, their cells are cut out of the sprites under them, 0xA240-0xAB5F: platforms drawn later than a figure, cut out dot for dot
- Depth: the game's own list order; the later record in front.
- Pictures: the game makes the shifted and mirrored pictures of a level itself while it plays, in bank 0, and their sizes stand only in the records that draw them. So they cannot be made ready in the file or at the level's start; each is turned into patterns at its first draw (588 in the whole recording), with all its source bytes compared at every later draw.
- Look pictures: none named: the pictures are made in play and are not in the start state the look reads, so no `Game mask` line can name them
- Default 1: met: every record but the platforms is a sprite
- Default 2: met: scenery, platforms, texts and panel stay on the ULA
- Default 3: met: the list's order, and what is drawn later over a figure is cut out of it
- Default 4: met: one fixed colour a kind, never read from the screen
- Default 5: met: a figure shows for exactly the passes the game draws it
- Design asks: outlines, colour differs
- See-through effect: no: 0xA2CB masks the ground out and draws ink; the open gaps inside a figure show the ground, its closed dark parts get a dark shade of its colour
- Clean scenery: not: the strips are drawn from the level's map in play
- Player figure: frame 737, 120,88-136,112: record 0xE500, type 1
- Figure outline: shape: 1 pixel up, down, left, right, black (the play area's background)
- NXC option: `No figure outlines`: pattern data only, the same code and speed
- Player colour: chosen ink 5, bright 1: the brief of this build (not the owner), 2026-12-30, "the knight keeps his": shown pale blue; the game gives him no colour of his own (he takes the cells' ink, which changes by level)
- Figure colours: by level (0x8001) and type of the record that is drawn, one colour a kind: knight pale blue, zombie green, dog, statue and red red, giant and magenta magenta, cyan cyan, pale pale blue, spark ice, tan and weapon tan, lime green, coral coral, princess pink, other grey. The game uses a type's number again in each level: level 3's round creatures (types 59, 167, 190) are coral, its icicles (166) ice, and the last scene's type 59 is the princess; her picture with the knight (3 bytes wide) has its first column of sprites in his colour. A figure that is hit is drawn once more as type 14 with its own picture and keeps its colour; the smoke after it is tan. The dog and the fly, the statue and the winged man are two records each, one kind. The table by level is LEVELS in the engine; a paint file paints by kind, the outline goes by kind too.
- Roles: body 1, inside 2, outline 3; entries 4-15 of each sixteen are free for painting.
- Speed: hooks at 28 MHz. The left-out blits' time is waited at the end of the list, behind the sprites' change. Where the hooks took longer than that, the game's logic 0x9173 runs at 28 MHz in that pass and what it saves is paid in; letters over the picture are drawn at 28 MHz, so that a line of text still stands before the beam comes.
- Blitter evaluation: not used: a cached figure needs no upload; a cut one 128 bytes a pattern, 800 T of 3.5 MHz for the most seen in a pass
- Colours kept: #244824, #486D6D, #6DB66D, #B6DAFF: owner 2026-12-29, "RE wwf, tan and pale blue are good enough - we determined in other games that these variations of colours can add a lot to games"
- Look moment 1: the first graveyard, the knight standing right of a crouching zombie: both whole, the knight pale blue and the zombie soft green where the original shows both in the ground's yellow; gravestones, grass, earth and panel alike.
- Look moment 2: the map of the five levels before play, no figure on it: both sides alike, the panel too.
- Look moment 3: the same map: alike.
- Look moment 4: the same map: alike; three of the four moments show no figure, so figures over scenery are judged by the replay and the emulator looks, not here.
- New feature: Solid figures over the scenery, no colour clash
- New feature: Figure outlines (option: none)
- Joystick: none: the game reads the port itself (0xB3E3 IN A,(0x1F))
- Pace start: 320-330:0; 480-484:0
- Pace keys: 7,9
- Pace pass: 0x8A9C
- Pace loop: 0xAC7A: not measured: the title and score pages wait there for a key (recording: frames 40 to 467 and 80,567 to the end); letters only, no figure moves
- Pace loop: 0x8B32: not measured: waits once in the recording (frame 471), when a level is set up; nothing moves
- Pace loop: 0x8A27: not measured: no wait there in the whole recording; it stands before a level's first pass
- Pace, how a pass waits: a pass runs inside the interrupt routine and no loop of play waits at a HALT, so looppace hears nothing; the verify counts each pass's frames (see Results)
- Later parts: held: the recording plays through all levels (80,802 frames) and loads nothing: every level is in the 128K's RAM. The text at 0x84DA says PLEASE STOP THE TAPE AND RESET TAPE COUNTER; it asks for no loading
- Load and save blocks: none: the recording loads and saves nothing, every level is in the 128K's RAM
- Speed revisit: 2026-12-30, pace 0.9981 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-30, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 690, (119, 87): look there); g not judged: items the notes keep on the ULA ("scenery, platforms, texts and panel stay on the ULA"), where they have the game's attribute squares: convert them, or `- Attribute squares: kept: <reason and evidence>`; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-30, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Observations (basis; scope: this recording)
- observed: the build writes one byte of its own into the game's memory, 0x5C11 (how many sprites are on show; nothing reads it now). No code of the game reads or writes 0x5C11-0x5C50. The start-up's tail and registers stand in zeros of the 128K's ROM 1, so 0x5C51-0x5CD0 is not touched.
- observed: figures 40 dots and wider are drawn on even lines; the game writes that back to 0xAC04, and from 48 dots on to the record's own line too (0xAA81 RES 0,(IY+8)). The hook does the same.
- observed: the blitters loop for ever at sizes the game does not have (unit cases use the 25 it has).
- observed: the logic 0x9173 always comes back (33,700 of 33,700) and uses no port but the key rows and the bank switch.
- observed: below 0x3900 the build's ROM is the 128K's ROM 1 byte for byte (0x004B-0x004C and 0x0B52-0x0B55 differ from the 48K's: 0xB9CD reads the first as random numbers).
- observed: a text that changes is cut out of the sprites one pass late.

## Results
- Simulator, first 3,000 frames of the build before the colours by level: 1,209 passes, the same in every register, memory, R and sprite dot.
- Whole recording (a run of 2026-12-30 that stamps nothing): 80,802 frames, 33,700 passes, one fault, at frame 31,545: figures appeared under a text that stood, and the text was cut out of them one pass late (2 dots). Letters are now noted with no figure on show too; that cut is clean since, the whole recording has not been run again.
- Pace of that run (model): 0.995 over all, 0.993 worst third. 313 of 33,695 passes end a frame later, 16 of those two; 329 frames of 69,259. About a third of the lost frames (113) stand by a new picture. The most lost together is 11 frames in 37 (frames 7,555, 16,527 and 29,720); the worst 100 passes run at 0.89. So pictures are not made ready at a level's start: no pass stops for more than two frames, and their sizes stand only in the records.
- Cuts of all levels (300 to 700 frames): each starts with an empty picture store, so its first passes make every picture anew: worst third 0.90 to 1.00. This shows a first sight at its worst, not play.
- Unit cases: 450, with interrupts inside the hook that has them on; 16 of 16 planted faults caught; quick run of 2,000 frames passed.
- OverSpec: the sprite build plays beside the plain one. JNext, walking (before the colours by level): 48 successive shown frames, the lit dots of figures and ground together the plain build's but for up to 6, where the outline covers tips of grass; speed 0.9992, worst third 0.9983. JNext, level 3 and the last level from states of the recording: figures as in the original; READY GO flashes in both.

## Lessons
- [local: at the JNext pictures of successive frames; cost 2 runs; a line of text over the figures flickered after a clean verify] failed: a hook of 340 T at each letter made a line of text lose its race with the beam: it flickered. The register and memory check cannot see that; look at successive frames wherever the game writes behind the figures.
- [local: at the pace step; cost 3 runs; figure lists with platforms or letters ended up to 30,000 T late] worked: when hooks owe time, run a routine of the game's own logic at 28 MHz for that pass and pay in what it saves. Conditions: no sound, no wait, no other way out, measured over the whole recording.
- [local: at the sheets of all kinds; cost 2 runs; a hit enemy, half a dog and two platforms changed colour] worked: a table of which types draw the same picture, over the whole recording, shows at once where a colour by type would flip (hit figures, platforms in another state).
- [local: at the free look check; cost 1 full round; the hit knight turned grey] failed: the types were counted over a recording whose player is never hit, so the type he has from the hit to his bones (2, set at 0x9860) had no colour. Let the player be hit once in a run without the recording, and list the types again.
- [local: at the unit cases; cost 3 runs; broad figures on odd lines left the record's line as it was] worked: sizes on odd lines, which no cut showed, brought up that the game corrects its own record.
- [local: at the sheets of all kinds, seen by the coordinator; cost 1 engine change and 2 sheet runs; round creatures in three colours, a princess in the knight's] failed: one colour a type number: this game uses its numbers again in every level.
- [local: at a sheet with one picture for every level and type; cost 1 run; the icicles stood in the demons' magenta] worked: a sheet by level and type, not by type alone, shows every reused number at once; a table by level with rows that undo each other costs a few dozen T a pass.
- [local: at the last scene's records; cost 1 run; both of them are one picture] worked: a picture of two creatures takes two colours by giving its first column of sprites another sixteen.
- [local: at the trial run of the whole recording; cost 1 whole run and 3 short ones; 3,000 frames and seven cuts had passed] failed: a shortcut that noted no letter while no figure was on show left a text uncut for a pass when figures appeared under it.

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
- 2026-12-30 finishing: colours by level and type; a trial run of the whole recording found one late cut under a text, repaired.
- 2026-12-30 the hit knight keeps his colour (type 2); looked at in JNext, 24 frames round the hit. One frame (981 there) shows a part of him while a new picture is made.
- 2026-12-30 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
