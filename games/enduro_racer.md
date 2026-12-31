# Enduro Racer (Activision, 1987, 48K) - engine: enduro_racer

The view is composed in a back buffer, black on the colour of the sky or the ground, and copied to the screen 5 to 6 times a second. Every
picture is ORed in: nothing covers anything, and a black rider in front of a black mountain is gone. The build draws the riders, the vehicles, the
player and the player's dust as hardware sprites. Every line of the patch starts off, and the picture is then the original's, dot for dot, in its one
colour. "Enhanced colours" gives the sprites colours of their own, behind what is nearer. Everything else is the game's own, its pace too.

Techniques: `patch.scratch-redirect`, `patch.pace-limiter`, `patch.restore-speed`

## New features
- New feature: A pad works from the title on, whichever controls are chosen
- New feature: Enhanced colours: riders stand out from the mountains
- New feature: Enhanced colours: nearer trees and rocks cover the riders

## Next session
Stage: 1.6 built (Painted scenery, Atari ST music, Enhanced movement), the first one for nxc. 1.5 was played on a real Next (KS3) on 2026-12-30: good. 1.6 itself not yet. Inputs: enduro_racer.z80 (the state after the tape), enduro_racer.rzx (23,209 frames).
Start with: the hardware checklist below, on a real Next. Ideas for later rounds are under "Approved defaults".

## Snapshot and start (0b)
- The state after the tape: `tap2sna.py --start 33030` on the TOSEC .tzx (MD5 38001ddd8c6b922383d25689b37cc7a5), then `python -m nexclash.enduro_racer --start`: PC 0x8106
  (LD SP,0 / IM 2 / EI / CALL the screen clear), I 0xB2, interrupts off, border 0.
- Tail: 53 bytes at 0x8010, set by the engine: 168 zero bytes of the place where pictures are turned before they are drawn. The set-up clears them again before the
  first plot. The converter's own choice, below the loader's stack at 0x6162, is the scenery's tables: it would have broken the later stages without a word.
- NEXLOAD writes over 0x5B00-0x5BFF, where the game has code: the build puts it back (`keep_printer_buffer`). Both boots checked.

## Suitability and coverage (stage 0)
- Moving figures: yes. One plotter (0x8F53 to the dot, 0x8F29 to the byte) draws figures and scenery; which is which is told by the caller, without one doubtful
  plot in 30,474.
- Decision: suitable.

## Observations (basis; scope: this recording)
- observed: plots by caller in the replay: 0x9615 (calls at 0x96F9, 0x96FE) riders and vehicles 4,323; 0x9FBE (jumps at 0xA094, 0xA097) the player 2,559; 0xA09A, 0xA0AE (jump at
  0xA0F0) his dust 778; 0x9F18 (jump at 0x9FBC) scenery 22,814.
- observed: one scale of distance for riders and scenery: (IY+4) of a rider, A at 0x9F18 for scenery; small is near. The road's list (0x5B00) says which distance
  a row of the screen shows, and feet stand on the row of their distance, 3 rows more or less; on a flat road row 190 at 0, 178 at 3, 166 at 7, 159 at 10.
- observed: (0x9137) is the player's speed, 0 to 10: how far the player comes in an update. 0xA341 moves the road by four times it, 0xA85B compares it with a rider's
  distance (+4 of its record) to see whom the player reaches. The player has no distance of their own: always 0, the nearest thing there is, and the dust with them.
  An earlier version of this line called it the player's distance, and the build drew the player behind nearer riders and scenery by it.
- observed: 0x98F5 copies the buffer (0xEB00-0xFDFF) to the screen, called at 0xA948 only; 0x9E7B puts the sky, mountains and ground back in it.
- observed: at a lap's end 0xA91C and 0xA928 print a text into the buffer over the figures, whole characters.
- observed: an update takes 5 to 21 frames, 8.3 on average. The plotter and the copier read the table of the rows at 0xFE00 through SP with interrupts on; the
  interrupt routine (0x643C) has a stack of its own and puts the word back that its return address destroyed. It makes the engine's sound with a timed loop (0x687F).
- observed: the game reads R once (0xADA6: which way a fall goes) and the ROM at 0x0200-0x03FF only (noise).

## Patch plan (STANDARD 4-5)
- Routine 0x8F53: figure plotter. Evidence: 0x910C ends it, LD SP,(0x7C38); the ORs into the buffer before it.
- Routine 0x98F5: screen copier. Evidence: 0xA948 calls it once an update.
- Chosen: patch.scratch-redirect (the game's own plotter draws each figure into a copy of the page its buffer is in: every dot is the game's, its shift and its clipping too).
  patch.pace-limiter, patch.restore-speed.
- The hooks' page (24) is at 0x2000 throughout; pages 25 to 28: the shapes, two empty buffers, the figures' store. The shapes (a figure's outside filled in) are worked out at the
  start from the player's own copy; no picture is in the engine.
- See-through effect: yes: the original shows the scenery through its riders. The build does not: a figure's body is black inside its lines.
- Who covers whom: by distance, the larger behind; the player at 0, and of things at 0 the player last (their dust after them, as the game draws it): nothing
  covers the player, in the air neither.
- Player colour: chosen ink 2, bright 1: red shows against every sky and ground of the five stages; the other riders bright magenta, the vehicles bright blue, dust white, as
  sprites have to be told from black mountains and from each other. The distances in colour to the nearest landscape: 98.8, 130.4, 137.6; white 50.9.
- Player figure: not told: ten pictures at 0x9127, drawn by 0x9FBE.
- Figure outline: none by default: the lines of the pictures are the figure's own. "Figure outlines" (NexClash's own build option, off) gives every kind a black one, as a paint file with `outline` 3 does.
- Painting (docs/COLOURS.md, the "figures" section): `player`, `rider`, `vehicle`, `dust`, each with a colour for its body (the picture's own dots, 1), its inside (2) and its outline (3). The pictures are
  made in play, so one picture of a kind cannot be painted by itself. Nothing is painted yet.
- The painting block (asm/enduro_racer_paint.asm, 825 bytes at 0x3680, the empty end of the hooks' page) is put in by a paint file and turns five calls of the hooks over to itself: a build without
  paint has none of it and is the same bytes as before. A dot of a picture always lies inside its filled shape, so a dot outside it is free to mean the outline: no third plane, and what covers the figure
  covers its outline too. The figure's box grows by a byte or a row only where the outline needs it.
- Room for outlines: 64 patterns an update (half of 128). In play all fit; three updates on the starting grid would take 72: the figures drawn first go back to the box their picture needs, and lose outline dots outside it (over the whole recording none that shows).
- Clean scenery: not needed: the scenery is one ink on one paper a band.
- Figure mask: none.
- Blitter evaluation: not used because the hooks have 75,000 T of an update to spare (median) at 28 MHz without it, and need no second path for older cores.

## Painted scenery (asm/enduro_racer_painted.asm, nexclash/enduro_racer_painted.py and _check.py)
- With "Painted scenery" on, every picture of the race is drawn in 256 colours on Layer 2 from the pack beside the patch, by the values the game itself works out: the sky and its turn,
  the road's rows, the marks on the ground, every picture of 0x8F53 and 0x8F29 with its place, size and distance. The panel and the texts are sprites. Off, or without the pack: the build above.
- The game goes on drawing its own picture below: its memory and registers are the original's after every update. The new view shows when its copy is on the screen.
- The panel's digits are read back from the game's own screen once an update, by its two fonts: a digit that was printed by any other way, or before the menu in play, cannot stay old.
- SCORE's last digit can be caught halfway through its change: the game prints it while the beam is there. The original does the same on its own screen, and the panel shows what is there.
- Large pictures stand at the exact x: the game puts what it shifts by whole bytes up to 7 dots to the left. Its own places and collisions are untouched.
- The road against the game's own dots, stages 1 to 4: 99,423 rows, 309 differ, for four reasons, all the game's:
  1. 204 rows of updates 2, 6 and 10 (the countdown at 13, 9 and 5): the game does not clear its buffer there and draws over the picture before.
  2. 87 rows: the sum of the road's middle and half its width runs over one byte (256 to 383), and the game leaves the edge out.
  3. 17 rows: the road's middle is outside the screen and the game's kerb is on the other side of the edge.
  4. 1 row: no right kerb where the edge is left of the middle of the screen, in a row of a run.
  Stage 5 has no edges in the original: the sand and the sea are painted by the road's list.
- Pace in OverSpec against the original, in each stage from the same moments: 1.000, 1.002, 1.000, 1.001, 0.995; the finish scene 0.980.
- 1.4: a pack that cannot be read is tried once more. After that "PAINTED SCENERY NOT LOADED" comes on the title with a number: 0 no pack that fits (or its head is damaged), 1 nothing in it usable, also not the second time, 3 the pages could be read and the
  race's pictures not.

## Atari ST music (asm/enduro_racer_music.asm, nexclash/enduro_racer_music.py, ymtune.py and _music_check.py)
- The three tunes of the Atari ST version (David Whittaker) on the Next's second AY, a line of its own that goes with every other one. NEXCLASH_MUSIC names the folder with the kept trace of
  the tunes' registers (made once from the SNDH archive's file, MD5 in the module); nothing of it is in the repository, and without the folder the build has no such line.
- Tune 1: title, credits, menu, demonstration. Tune 2: a race. Tune 3: the lap table and a new name. The SNDH file has no names for its tunes, so which one belongs where is a guess.
- Each tune once round: 1,680, 8,533 and 2,560 frames; 9,751 bytes packed (seven streams, a small LZ, rings of 2K) in pages 22 and 23, the rings in 30 and 31. No samples and no envelopes in them.
- The clock is the game's interrupt, which it never turns off. The player says which tune by the game's memory alone: the return address at the foot of its stack and its table of the
  picture's rows; in a hook, where the game's pages may be away, it goes on with what it had.
- 1.4: the tune is in front (the owner could hardly hear it in 1.3 for the engine). The second AY is made mono, so both voices of the race come from both sides: RMS 2033, before 1062 left and 877 right.
  The engine steps back: the beeper has one level only, so its loop runs on with its time and without its sound, and its note, the one the game has for a 128K, is made on the third AY: 655, before 1797. The crashes
  and the touches stay the beeper's. The third AY is not the way to a louder tune: two chips with the same registers can be in opposite phase and take each other away.
- The game's own two tunes ("AY sound") play with their channels at volume 0.
- In the pause, and with G or H down, the second AY is silent and the tune stands: the menu in play knows only the first. A key of these that the player has chosen as a control does not stop it.
- A frame takes 1,200 T of 3.5 MHz, 1.7 % of the time; a hook takes it out of its waiting, else it goes to the debt. The race with it: plain +0.45 %, painted +1.6 % (without it +0.15 % and +1.2 %).
- With the line off the build has two empty banks (11 and 15) and is else the same bytes.

## Enhanced movement (asm/enduro_racer_ahead.asm, _move.asm, _refresh.asm, nexclash/enduro_racer_sizes.py and _moved_check.py)
- A line of its own, off at the start, which needs "Painted scenery". The game shows a new picture 5 to 6 times a second; with the line on there are pictures in between, one every two frames,
  drawn from where things were to where they will be. A third set of hooks, in pages of its own: with the line off nothing of it is in memory's way and the bytes that run are 1.3's.
- The game's step is worked out at once, at 28 MHz, when a picture has come on show; what it would draw is noted with its registers and drawn later in the same order (46 notes at most, room for 60).
  What the original takes for it is counted, and the game's own picture comes at the original's time, plus one frame (20 ms) for all pictures alike: without it the first one in between was often missing.
- The keys are read when the original reads them. For the throttle, the brake, H and R the step waits. The steering's reading comes much later: the step is worked out with the keys as they are, and if they are
  others at the original's moment, everything behind the steering is put back from a copy and done again. After every update the memory, the registers and the sound chip's values are the original's.
- Not in between, with how it is known: a crash and getting up (0x916E), the noise of one (0x6462), a new stage (0x5E23), the count to the start (0x5E24), a thing without a partner in the picture before: a rider by the
  place of their record and its count of owners, scenery by its place in the stage's list and the way the road has gone. What goes comes off with the game's picture, what is new comes with it.
- In a touch the beeper makes a noise with the processor, and nothing can be drawn: the update with the touch keeps the original's gap, the one after it is smooth again.
- A picture that would come too late is left out. Never the game's own.
- Sizes: with 2 MB each thing has one series of sizes about 7 % apart, made when the patch starts from the pack's largest pictures (13 series, 271 pictures, pages 96 to 150); with 1 MB the pack's own sizes, 10 to 20 %
  apart, so things grow in larger steps there. If one of the series cannot be read the line works with the pack's own.
- The core: from 3.03 on (the DMA's second dimension). Read once at the start; before it the line does nothing and the race is the painted one as it is without it.
- The change of a picture and the panel's digits with it are made in the interrupt, up to 2.3 ms: that time is taken out of the step's, which counts eight times, and is waited less. The
  same holds for the tunes' player and for the way in and out of the interrupt (126 T, measured): with the player counted into the step the race with the tunes was about 1.9 % slower than without them.
- Pace in OverSpec, 1.5 with painting, tunes and movement on, against 1.0 from the same recorded places: 430 equal updates of the five stages (69 s), -0.53, +0.63, -0.17, -0.18 and +0.00 %, together -0.09 %. The runs are
  counted in whole frames, so a stage's own number is good to about half a per cent.
- Different pictures a second there, driving, the updates with a noise or a crash left out: stages 1 to 5 23.6, 23.3, 23.4, 23.5 and 23.9; with them 21.5, 19.9, 21.8, 22.9 and 21.7. Of the gaps between two pictures 88 to 89 % are
  two frames, 11 % three, less than half a per cent four.
- A rider is the same one from the picture before if they are 16 nearer to 8 farther than expected: with 17 a rider passed at 9 or 10 an update had no pictures in between (25 updates of the recording).
- The second AF: the marks' routine leaves something in it if the bike flies without its legs, in a stage with marks (0xA048; one update of the recording, 1034). Nothing reads it before it is written again (1,295 updates,
  and the four places with it, go on alike). The build leaves the value of the update before. The check allows this one difference there only, registers A' and F' only, and counts it.

## The panel's digits and the pictures (1.6)
- With "Enhanced movement" the panel's digits that belong to a picture are made in the interrupt that shows it. The game goes over to its own speed when G and H go down for the menu; if TIME changes in that very update, the game
  prints its digit at once, while the smooth picture before still waits. In 1.4 and 1.5 an interrupt in those 1.4 to 2.8 ms made the picture's digits in the middle of the game's, through the same port for the sprites' patterns: a few
  dots in the wrong place at the panel's upper edge, or half an old digit, until that digit was made again. Found by the comparison at one place of 2,618, with the menu's keys.
- 1.6: such a digit is finished first and the picture's come right behind it, less than a frame later.
- The check does the update in question with the beam at one line after the other until an interrupt falls into a digit, at a change of one digit and of two, with a noise, at a new stage, in a fall and with a fall up to two updates
  behind it, and compares the panel's dots with the digits after each one that is made.

## The hooks' clock (1.5)
- asm/lib/hlib_pace.asm reads the screen's line, which starts again every frame: of more than 312 lines between two looks a frame is lost, and the update gets up to 20 ms longer. An interrupt with the tunes holds up to 159 lines, so
  the hooks may work for 153 lines at most without a look.
- Until 1.4 some stretches were longer. With painting, tunes and movement, the whole recording in runs of 8 updates: 62 frames lost in 2,618 updates, 56 of them in the first update of a run, which is made at the game's own speed as at a
  start. 60 lay from the end of the picture over the copy to the wait. With painting and tunes, without movement: 8 in 1,320 updates, all in the ground with its marks.
- 1.5 looks more often: between the parts of a picture, at every fourth thing, in the halves of a new sky, between the ground's pages, while a page is unpacked and a box is drawn. The same updates again: none lost.
- 1.6, every update of the recording once in each painted build: none lost. The longest stretch is 238 lines with painting, 244 with the tunes, 246 with movement, 249 with both.
- The check has a rule for it (`Looks` in nexclash/enduro_racer.py): every stretch between two looks, in every build and every simulated run. A stretch of more than 312 lines is a fault, and so is the longest without interrupts and the
  longest interrupt together, as where the interrupt falls is chance.
- Known and left as it is: in the plain build, since 1.0, writing the figures' sprites can take 245 lines without a look; with an interrupt in it that is more than a frame. Over the whole recording it loses 3 frames in 2,628 updates (the
  same with "Enhanced colours"), so one update of 120 to 175 ms in about 900 comes up to 20 ms late; the plain race as a whole takes 0.16 % longer than the original's. The stretch right before it is 205 lines, with the longest interrupt
  (110) 3 more than a frame; nothing was lost there yet. The check counts these two and names them, up to 250 lines; any other is a fault. The cure is one look more in that routine.

## Approved defaults
- Pace: the original's. Colours: off at the start, as every line of the menu: the original's black see-through figures (the owner's rule, 2026-12-30). "Enhanced colours" is the set behind the line.
- Controls: the game's keys and its key menu; a pad (port 0x1F) always works beside them, its Start pauses. G and H together are not the pause (H), so the menu in play opens.
- Sound: as on a 48K, the beeper alone. The game sets the AY chip's volumes with the beeper too (0x6432, 0xA15D, 0xACD6) and leaves channel C on one note: nothing to hear on a 48K, a steady
  whistle on a Next. Those volumes are 0. "AY sound" gives them back and sets 0x7C2F to 0: tunes, engine and crashes by the AY chip, as on a 128K, without the beeper's timed loop: a fifth more pictures a second, the original's
  own difference between the two machines.
- Later, not built: the hooks wait 75,000 T (median) of 3.5 MHz an update, so a somewhat faster and more even pace ("Enhanced speed") is within reach; the arcade's colours for the riders and painted scenery.

## Pacing measurement
- Pace pass: 0xA951
- Pace keys: K:4
- OverSpec, the demonstration, 152 updates with the same values in both: 8.316 frames an update in the original, 8.306 in the build: -0.11 %.
- The simulator, runs of 12 updates with the interrupts of a 48K: within 0.5 %. The time the original's plots take is worked out for each (`owe`) and waited out before the copy.
- The least time to spare in an update: 2,094 T of 3.5 MHz; what runs over is taken off the next.

## Dependency investigation
- The build carries Sinclair's ROM (the alt ROM at 0x0000-0x1FFF): the noise is made of the ROM's bytes at 0x0200-0x03FF, which the Next's own ROM need not have.
- After every update all memory but the figures in the buffer and on the screen is the original's, and every register but R. Left different on purpose: the word the plotter keeps
  SP in (0x7C38), the place pictures are turned in (0x8000-0x80FF), and the plotter's own operands after a covered figure: each is written before it is read (runs of 12 updates in a row are the same).
- 1.0, known and harmless: after an interrupt two words of the interrupt routine's own stack (0x6574 to 0x6577) are not the original's. They hold the return addresses of
  the hooks called there, lie below the stack pointer, and the game writes them before it reads them. The painted build jumps to its hooks and has a stack of its own for
  them: there these words are the original's too.
- Nothing but the plotter and the copier reads the buffer: no collision depends on it.
- 0x5B00 to 0x7FFF, 0x8000 to 0xFFFF: no byte is taken from the game.

## Results
- The whole recording (23,209 frames, 2,626 updates, 7,675 figures, 22,871 pieces of scenery): registers, memory, buffer, screen and every sprite dot as they have to be. The dots a sprite has to show
  are worked out apart from the hooks: the game's plotter alone on an empty buffer, a flood fill, the distances.
- End of play after every one of them: the screen is the original's, dot for dot, and no sprite is left.
- Painted: two paint files (all kinds with a black outline; mixed colours, the dust without an outline) over the whole recording: every dot of body, inside and outline where it has to be, 699,636 outline
  dots, none lost; everything else the original's; the first plot to the end of the copy +0.6 % of the original's time. A paint file on the finished .nex gives the bytes the builder gives with it, and goes off again.
- Units: the 41 shapes, a full list of each kind, a new stage, interrupts at any instruction, the original's colours, runs of updates in a row. 12 of 12 planted faults caught.
- Sound: the interrupt routine's loop always ran at the game's speed. 24 interrupts in a row at each of 12 updates, in both tunes from their start and with a crash:
  "AY sound" sends the values the original sends on a 128K to the same ports; without it the same but for the volumes, and in 5,000 interrupts of each tune nothing raises one.
- Heard in OverSpec, 38 seconds of play with crashes, each source by itself, against the original with the same keys: the beeper's pitch the same in every 2 seconds, its level within 2 %, the
  AY chip silent; "AY sound" as the original with 0x7C2F at 0; the same time and speed at the end.
- Visible colour: all 768 colour cells after every update, the build's against the original's: 0 unlike.
- Controls: every key and every button at each of the six reads; the pause with seven scripts of keys (G and H in both orders, a pad).

## Hardware checklist
Build: the patch from the NexClash menu.
1. Enhanced colours on: the riders, vehicles and the player in their colours, in front of the mountains and behind nearer trees and rocks, in all five stages; nothing in front of the player.
2. The engine's sound and the tunes as in the original; the pace as in the original.
3. The menu untouched: one colour, black figures, as in the original.
4. The end of play and the record table: no figure left over them.
5. G+H in play, each line on and off; the game goes on where it was. H alone pauses, R alone leaves the game, as in the original.
6. A Kempston pad, chosen in the game's menu: all of the game.

## Lessons
- [local: at the first build; cost not measured; found by reading the bytes under the tail, as no replay from the recording's own snapshot shows it] failed: the converter's place for the start-up code, below the
  loader's stack, was data of the later stages. Read what is there, and prefer bytes the game writes before it reads.
- [local: at the first check of the whole recording; cost 1 run; 11 updates of 876 differed] failed: a text the game prints into the buffer after the figures covered them in the original and not in the build. Look for every
  writer of the buffer between the last plot and the copy, not only the plotter's callers.
- [local: this game prints and draws in its buffer from many places, so a list of its writers is never sure to be whole] worked: a third machine, the original with its figures' plots taken out, gives the buffer and the screen a build with sprites has to have, whatever else the game draws there.
- [local: this game's plotter shifts pictures in place and wraps in a page of 256 bytes, which a new renderer would have to copy] worked: the game's own plotter run again on a page with an empty buffer; a model of it was wrong for 14,660 plots at first (its shift has a fault of its own).

- [local: at the first listening; cost 2 stamped runs; the game leaves an AY channel on one note in its beeper mode, which a 48K cannot sound] failed: "the same values to the same ports" was taken for
  right sound, and the first cure missed the third place that sets a volume, the end of a crash. Record each sound source by itself, in play with every effect, before the long run.

- [local: after 1.4 was packed; found by the check's own time rule at one of 312 states] failed: "at least one look at the clock a frame" was kept by reading the source. Measure the longest stretch in every run and add the longest interrupt.
- [local: after 1.5 was handed over; found at one of 2,618 places, by keys at a chance moment] failed: the interrupt and the main program both wrote sprites' patterns, through a port whose place cannot be read back. Give such a port one
  owner at a time, and make the moment on purpose in the check: chance alone needs hundreds of runs to meet it.
- [local: at the same time] failed: a planted fault was tried at one place, and a change of the build's timing moved the place away: missed, though it made a step 38 ms too long. Try each at several places, and give it a rule of its own.

## Friction
- reuse: the simulator with writable low memory was in sk.py and bankednext.py. For the painted build a model of Layer 2, the sprites, the DMA and the Copper was written here.
- retries: counted runs were lost. The first readings of the steering were judged by the first of two readings only, and the numbers from them were wrong. One whole comparison was started as `python -m nexclash.enduro_racer`, which loads
  the module twice: two sets of workers ran at once and the movement part stopped. The check refuses that now. Another ended early at a fall, by a fault of the check.
- environment: a run of all parts takes over half an hour with three workers, and OverSpec's measurements want the machine to themselves, so the two had to wait for each other.
- hand-rolled: scripts for one question each (the pace by recorded places, pictures a second, how long from a key to the first changed picture, lost frames by update). The clock's rule and the search for the moment of a digit went into the
  check; the others were not kept.
- scratch: the probes are dropped; the packages 1.1 to 1.5 stay with the owner's files.

## Technique use
- patch.scratch-redirect: used
- patch.pace-limiter: used
- patch.restore-speed: used

## Lesson use
- [none: no shared lesson changed the design]

## Stage log
- 2026-12-29: engine, checks, patch.
- 2026-12-29: painting support; the builds without paint are the same bytes.
- 2026-12-30: painted scenery (1.1), the painted pages (1.2), Atari ST music (1.3), Enhanced movement (1.4).
- 2026-12-30, 1.4: when a fall is over the view stays as it was, as in the original; 1.1 to 1.3 showed an empty landscape there for about 0.2 s.
- 2026-12-30, 1.5: no frame lost by the hooks' clock any more (above). Nothing else of the race is changed. Played on a real Next (KS3): good.
- 2026-12-31, 1.6: the panel's digits and the pictures (above). Only the hooks of "Enhanced movement" are changed.
