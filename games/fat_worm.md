# Fat Worm Blows a Sparky (Durell, 1986, 48K) - engine: fat_worm

Techniques: `patch.steady-busy-scenes`, `patch.pace-limiter`

The original's own pace and look by default, with new controls. Options: a steady pace, pictures between the steps; cheats and harder lines. No colour work:
the play area is one colour on black, with no clash.

## New features
- New feature: Enhanced speed: the same speed in every scene
- New feature: Enhanced scrolling: pictures between the steps
- New feature: A new key layout, the cursor keys and pad buttons
- New feature: With Enhanced speed, short taps count

## Next session
Stage: test patch 0.2 made (NexClash's nxc tools, not `auto`), played in OverSpec only; 0.1 was on a real Next. NOT done, and needed before a pull request: `auto`,
docs/sites/fat_worm.json (the engine is not registered), docs/records/fat_worm.json, `scenery_map`, a B2 stamp, 0.2 on a real Next.
Checks to run: `python -m nexclash.fat_worm --check RECORDING.rzx` (half an hour: the reading of the recording alone takes 11 minutes).

## The original
- The loop is 0x7638-0x779D, a pass a picture, with interrupts off and no wait: a pass takes as long as its picture. Over the recorded game (one game from
  the start to the win, 32,057 passes): 3.9 to 20.5 frames, 5 % under 5.6, median 7.5, 95 % under 11.1.
- 0x9CF1 moves the worm, 0xD438 the rest, 0xAAF3 makes the drawing list, 0xEAA9 clears the picture at 0xF000 (sound, period 0x8056), 0xB2F4 draws,
  0xE9E8 copies to the screen (sound, period 0x8055, tune at 0xE4AE).
- 0xCE0A draws the map, all of it again when the worm enters another part of the board or a spindle is taken: up to 517 lines at 3.5 MHz.
- The drawing list at 0xEB7E has no limit of its own: past 0xED2D with 17 objects on the board. Nothing between it and the stack is free.
- 0x7C13 looks at the keys (table 0x7BE0) into 0x8057: bit 0 right, 1 left, 2 faster, 3 slower, 4 halt ("bouncer" on the redefine screen), 5 blaster, 6 burper, 7 quit.
- The bugs on the worm's four parts are counts at 0x7F5A, 0x7F6A, 0x7F7A, 0x7F8A; 0x77A7 ends the game when all four have one. A part with
  more than one passes one on.
- The ROM is used for its letters alone (0x3D00, read at 0xE9CA).

## The build
- With every line off each hook goes straight on to the game's own routine at 3.5 MHz: about 1,070 T-states a pass more than the original.
- "Enhanced speed" (and the two lines that include it): the six drawing calls and the map run at 28 MHz; the clear and the copy at 3.5 MHz while they make a sound.
  `s_show` copies the picture 6 frames after the last one, as the beam leaves it. The clock is the Next's video line, read at least once a frame.
- "Enhanced scrolling": up to two pictures between the last step's (P) and this one's (Q), 2 frames apart, drawn by the game's own routines on copies of its pages
  (8K pages 23 to 28), with the worm, its four parts, their corners and the things put on their way from P to Q. A picture is made for the frame it can be
  ready for, by what the last one took (`took`), and as far on as the time then is: 85, 128, 171 or 213 / 256 for frames 2 to 5 of 6. No time: no picture;
  the step's own picture never waits for one. What is seen is one step (0.12 s) behind the game.
- Picture 1 is made between 0xAAF3 and the step's own drawing, picture 2 after that drawing, both from what the pages held right after 0xAAF3 (`kept_now`):
  the drawing changes counters of its own.
- The sound of the clear runs its loop alone, at 3.5 MHz (`sweep`: 0xEAA9's instructions), and the clear is done after it at 28 MHz. The sound of the copy is made
  by the game's own copy, over the same picture, which was already shown.
- No in-between while the worm would be over one edge of its square and not yet over the other of the two it crosses in one step, when it jumps (8 units), or when a part comes or goes.
- The hooks are in bank 11, mapped at 0x2000 over the ROM; `start` copies the letters there from the ROM of the player's machine. Their variables
  are in game code that no longer runs (0x7C48, 0xD340), as are the menu's option bytes and the way in of the G+H menu (0x7C2D). An option is on when its byte is 0.
- 0x5B00-0x63FF holds the wall patterns, which the drawing reads: nothing of ours goes there.
- The death and win scenes (0x7860, 0x78C9) have a drawing loop and a tune of their own, and play as on the tape.
- Options: see `CHEATS` and `TOGGLES` in nexclash/fat_worm.py.

## Results
- Test patch 0.1 (.nxc MD5 9a02c8eaf12412d641adf3d81c965c60: the steady 6-frame pace and the new keys) played by Jon on a real Next, 2026-12-29: "it looks good". Not
  point by point: the pad, the sounds and each cheat are not claimed on hardware. Nothing newer than 0.1 has been on a Next.
- 0.2, side by side, all 32,057 passes, the player's own controls, five ways (every line off; Enhanced speed; Enhanced scrolling; Harder: faster game; the last two
  together): no byte of memory (picture and drawing list included), sound value or SP differs, and the pages and the speed are put back every pass.
- Every line off, OverSpec against a 48K, 18 scenes, 766 passes: +0.15 % (a scene +0.07 to +0.27 %). On the simulator, every pass: +0.20 %, the most +0.35 %.
- Enhanced scrolling, all passes, the time of core 3.02 (a clock more for each memory read): 63,295 of 64,114 possible pictures shown, 121 of them a frame later than made for; with
  the faster game 60,884, 66 late. Each is, pixel for pixel, the picture of an independent model (`Drawing`); none is over 300 pixels further from its nearer
  neighbour than the two neighbours are from each other. Random bytes in the extra pages at the start change nothing (four stretches of 600 passes).
- Enhanced scrolling, OverSpec, 18 scenes, 600 frames each, faster and the blaster held (a sound in half of the passes; in the recording 8 %): every step 6 frames after the last. Core 3.03.03:
  16.0 to 25.0 pictures a second, 25.0 in ten scenes; core 3.02.05: 14.2 to 25.0. With the faster game (3.03.03) every step 5 frames, 14.4 to 29.4. No copy meets the beam
  (39 lines, 48 on 3.02.05).
- Sound, OverSpec against a 48K, four scenes, 638 gaps between changes, five ways: as many changes, the same levels; a whole sound -0.9 to +1.2 % as long.
- Enhanced speed, OverSpec, 600 frames in each of 18 scenes, the five heaviest of the recording among them: every picture of the loop 6
  frames after the last, none late; with "Harder: faster game" 5. Each copy starts within half a line of the same place in the frame; in 4 of the 36 runs within one line.
- Each line of the menu seen to do what it says, from the patch's own menu; the bugs' lines in all 64 cases.
- G+H (the cheats and the two Enhanced lines): five starts, both orders, every line on and off again; 0x50 = 0xFF and 0x51 = 0x16 in 300 of 300 passes at the hook.
- The redefine screen: eight new keys, all played with; its key repeat is the original's.
- Nothing of the game writes to the hooks' page (0x2000-0x3FFF): the original over the whole recorded game, on a machine whose low memory can be written, writes
  only 0x0000 and 0x0001 (every pass), 0x0020 and 0x0040, where the ROM still is; the build in 18,000 frames of play in OverSpec, nothing. `nexclash.hookpage`
  itself was stopped after 45 minutes, not finished.

## Lessons
- [local: at the hooks' place in memory; cost not measured; a scan of what stayed zero was taken for a limit] failed: hooks put in RAM that a recording left at
  zero. A list without a limit reached them in play the recording never had. Read the code that fills a list for its limit.
- [local: at lockstep; cost not measured; the compare left out the hooks' own memory] failed: the game's writes over the hooks were not seen. Compare the
  original's writes there too.
- [local: at the pace check; cost not measured; the times of whole seconds hid it] failed: a line clock lost a frame when a rare call (the map, 0.8 % of the
  passes) took more than a frame between two readings. A memory compare does not see time: log the time of every picture in the heaviest passes.
- [local: at the cheats; cost not measured; the trial counted deaths only] failed: "three bugs kill" by changing a count from 4 to 3 gave more deaths, and still
  let four bugs live. Try every case of a rule, not the total.

- [local: at the in-between pictures; cost: two rounds; seen in three pictures of 63,000 by the model] failed: the second picture was made from the pages as the step's own
  drawing had left them, and the drawing advances counters. Keep the state from before the drawing for every picture made after it.
- [local: at the DMA copies; cost not measured; every emulator copied right] failed: one start-up copy ran at 3.5 MHz, which core 3.02.00 gets wrong (TECHNIQUES 1.0). The model
  machine now refuses such a copy.
- [local: at the planted faults; cost 18 minutes] failed: a fault that took out a write whose byte was already right changed nothing, and the check rightly did not see it.
  A planted fault has to change what is played.

## Technique use
- patch.steady-busy-scenes: used: the drawing at 28 MHz, one length for every pass
- patch.pace-limiter: used: the wait on the video line in `s_show`

## Lesson use
- [none: no shared lesson was read for this test patch]
