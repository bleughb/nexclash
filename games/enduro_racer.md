# Enduro Racer (Activision, 1987, 48K) - engine: enduro_racer

The view is composed in a back buffer, black on the colour of the sky or the ground, and copied to the screen 5 to 6 times a second. Every
picture is ORed in: nothing covers anything, and a black rider in front of a black mountain is gone. The build draws the riders, the vehicles, the
player and his dust as hardware sprites in colours of their own, behind what is nearer. Everything else is the game's own, its pace too.

Techniques: `patch.scratch-redirect`, `patch.pace-limiter`, `patch.restore-speed`

## New features
- New feature: A pad works from the title on, whichever controls are chosen
- New feature: Riders stand out from the mountains
- New feature: Nearer trees and rocks cover the riders

## Next session
Stage: built and verified against the recording; the patch packed. Inputs: enduro_racer.z80 (the state after the tape), enduro_racer.rzx (23,209 frames).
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
- observed: one scale of distance for all: (IY+4) of a rider, A at 0x9F18 for scenery, (0x9137) for the player; small is near. Scenery nearer than a figure
  has dots over it in 318 plots of riders, 64 of the player, 12 of dust.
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

## Approved defaults
- Pace: the original's. Colours: on, with the original's black see-through figures as the other choice of the menu's line.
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
1. The riders, vehicles and the player in their colours, in front of the mountains and behind nearer trees and rocks, in all five stages.
2. The engine's sound and the tunes as in the original; the pace as in the original.
3. Enhanced colours off: black figures as in the original.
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

## Friction
- reuse: [none: the simulator with writable low memory was in sk.py and bankednext.py]
- retries: [none: no counted run was lost]
- environment: [none: nothing beyond the usual setup]
- hand-rolled: [none: the times of the updates were logged with OverSpec's watch]
- scratch: [none: probes dropped]

## Technique use
- patch.scratch-redirect: used
- patch.pace-limiter: used
- patch.restore-speed: used

## Lesson use
- [none: no shared lesson changed the design]

## Stage log
- 2026-12-29: engine, checks, patch.
- 2026-12-29: painting support; the builds without paint are the same bytes.
