# Fat Worm Blows a Sparky (Durell, 1986, 48K) - engine: fat_worm

Techniques: `patch.steady-busy-scenes`, `patch.pace-limiter`

A steady pace, new controls, cheats and harder lines. No colour work: the play area is one colour on black, with no clash.

## New features
- New feature: The same speed in every scene, without the slowdown
- New feature: A new key layout, the cursor keys and pad buttons
- New feature: A short tap between two pictures counts

## Next session
Stage: test patch 0.1 made (NexClash's nxc tools, not `auto`), played in OverSpec only. NOT done, and needed before a pull request: `auto`,
docs/sites/fat_worm.json (the engine is not registered), docs/records/fat_worm.json, `scenery_map`, a B2 stamp, a game on a real Next.
Checks to run: `python -m nexclash.fat_worm --check RECORDING.rzx`.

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
- The six drawing calls and the map run at 28 MHz; the clear and the copy at 3.5 MHz while they make a sound. `s_show` copies the picture 6 frames after
  the last one, as the beam leaves it. The clock is the Next's video line, read at least once a frame.
- The hooks are in bank 11, mapped at 0x2000 over the ROM; `start` copies the letters there from the ROM of the player's machine. Their variables
  are in game code that no longer runs (0x7C48, 0xD340), as are the menu's three option bytes and the way in of the G+H menu (0x7C2D).
- The death and win scenes (0x7860, 0x78C9) have a drawing loop and a tune of their own, and play as on the tape.
- Options: see `CHEATS` and `TOGGLES` in nexclash/fat_worm.py.

## Results
- Side by side, all 32,057 passes, the player's own controls: no byte of memory (picture and drawing list included), sound value or SP differs.
- Pace, OverSpec, the final patch, 600 frames in each of 18 scenes, the five heaviest of the recording among them: every picture of the loop 6
  frames after the last, none late; with "Harder: faster game" 5. Each copy starts within half a line of the same place in the frame; in 4 of the 36 runs within one line.
- "The original's own pace": passes in 400 frames within 4 % of a 48K in six scenes.
- Sound: 138 changes of the speaker for a shot with the original's gaps (median 1,714 T); the clear's sound the same in three scenes.
- Each line of the menu seen to do what it says, from the patch's own menu; the bugs' lines in all 64 cases.
- G+H: five starts, both orders, every line on and off again; 0x50 = 0xFF and 0x51 = 0x16 in 300 of 300 passes at the hook.
- The redefine screen: eight new keys, all played with; its key repeat is the original's.
- Nothing of the game writes to the hooks' page (0x2000-0x3FFF): the original over the whole recorded game, on a machine whose low memory can be written, writes
  only 0x0000 and 0x0001 (every pass), 0x0020 and 0x0040, where the ROM still is; the build in 18,000 frames of play in OverSpec, nothing. `nexclash.hookpage`
  itself was stopped after 45 minutes, not finished.

## In-between views (measured, not built)
From the original's times in every recorded pass, at 28 MHz; the second figure allows a quarter more time for memory wait states.
- The work of a pass without sound: median 1.0 / 1.2 frames, longest 2.6 / 3.2, of the 6. With both sounds: median 2.7 / 2.9, longest 4.2 / 4.8.
- One more view (0xAAF3, 0xEAA9, 0xB2F4, 0xE9E8): median 224 / 280 lines, longest 583 / 729.
- One view in between (16.7 pictures a second) has the time in 100 % of the passes without sound, 99.9 / 98.6 % with both. Two (25 a second): 99.9 / 98.5 %
  and 97.9 / 93.2 %. Three: 98.3 / 95.9 % and 90 / 62 %. Two, left out when the time is short, is the one to try.
- It would need: the places and turns of the last pass and this one kept, a mean of them put in for the view and the game's own put back after it. 0xAAF3 is
  not free of effects: it counts 0x8067 down (0xAC4C) and each 0xFB object's life at IX+1 (0xAEC1), so those are saved round it too.
  What is shown would be up to one pass (0.12 s) behind the game, or a guess ahead of it. Bugs that jump and shots need a rule of their own.
- 0xAF63 also puts new things on the board: once a pass only, so an in-between view leaves it out.

## Lessons
- [local: at the hooks' place in memory; cost not measured; a scan of what stayed zero was taken for a limit] failed: hooks put in RAM that a recording left at
  zero. A list without a limit reached them in play the recording never had. Read the code that fills a list for its limit.
- [local: at lockstep; cost not measured; the compare left out the hooks' own memory] failed: the game's writes over the hooks were not seen. Compare the
  original's writes there too.
- [local: at the pace check; cost not measured; the times of whole seconds hid it] failed: a line clock lost a frame when a rare call (the map, 0.8 % of the
  passes) took more than a frame between two readings. A memory compare does not see time: log the time of every picture in the heaviest passes.
- [local: at the cheats; cost not measured; the trial counted deaths only] failed: "three bugs kill" by changing a count from 4 to 3 gave more deaths, and still
  let four bugs live. Try every case of a rule, not the total.

## Technique use
- patch.steady-busy-scenes: used: the drawing at 28 MHz, one length for every pass
- patch.pace-limiter: used: the wait on the video line in `s_show`

## Lesson use
- [none: no shared lesson was read for this test patch]
