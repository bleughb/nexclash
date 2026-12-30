# Fat Worm Blows a Sparky (Durell, 1986, 48K) - engine: fat_worm

Techniques: `patch.inbetween-views`, `patch.steady-busy-scenes`

The original's own pace and look by default, with new controls. Options: a steady pace, pictures between the steps; cheats and harder lines. No colour work:
the picture is black on one colour, with no clash.

## New features
- New feature: Enhanced speed: the same speed in every scene
- New feature: Enhanced scrolling: pictures between the steps
- New feature: A new key layout, the cursor keys and pad buttons
- New feature: With Enhanced speed, short taps count

## Next session
Stage: stage 3 done (the whole recorded game, stamped). Jon played test patch 0.2 on a real Next on 2026-12-29 and approved it for release; no single point of the
checklist below was reported. The engine's bytes are those of 0.2. Inputs: fat_worm.z80 (sha256 34a7d570aa17), fat_worm.rzx (sha256 871c2d158dde, 257,912 frames).
Start with: the hardware checklist, when somebody plays the released patch.

## Snapshot and start (0b)
- 48K, PC 0x7C92, SP 0xF000, IM 1, interrupts off (and off for the whole game), border 1. The state after the tape, as its loader leaves it: `tap2sna.py` on the TOSEC .tzx
  (MD5 3e94bc0ebd159b3e1696ba24f9f3210d), then `python -m nexclash.fat_worm --start`.
- The two TOSEC .z80 files that are 48K match the sites table too. Bytes that differ from file to file (0x7CCB, 0xEFEC-0xEFFF, 0xFFD0-0xFFFF: what the loader left) are never
  read; the build gives them one value, so that every file gives the same build.
- Start-up code: 79 bytes at 0x8004, where the tape leaves zeros; `start` clears them again. The plain .nex has no such place (0x8005, 0x8006 and 0x8053 are read before they are
  written): there the bytes are put back (`tailplace.PlainAltrom`).
- 0x5B00-0x63FF holds the wall patterns, which the drawing reads. NEXLOAD writes over 0x5B00-0x5BFF, so the .nex files of `auto` put them back (`build(browser=True)`); both
  starts are checked. The engine's bytes in test patch 0.2 come from `build()` without that code: a start of them through NEXLOAD is not covered.

## Suitability and coverage (stage 0)
- Moving figures: likely (the survey: pixel memory drawn again through 97 % of the first 15,000 frames); the whole picture is drawn anew each pass.
- GATE: OK (first 15,000 frames; the checks below use the whole recording). 15 places that write the screen were not reached in them: 8 are the end scene (0x78A4-0x78C0), which the
  whole recording runs; 7 are the halted game's screen (0xD05E-0xD071, 0xD346-0xD353), which it never shows: run in OverSpec with the build, halted and gone on again.
- Machine-played calls: 0 (the recording is a person's play)
- Later parts: none: nothing loads later: the one load routine left in memory (0xFB53) is never called (`python -m nexclash.laterparts`).
- Clash: none in the picture: its 512 colour cells never change. The survey's 7 % of frames have theirs elsewhere on the screen.
- Decision: suitable for its pace and its view; no colour work

## Observations (basis; scope: this recording)
- observed: the loop is 0x7638-0x779D, a pass a picture, with interrupts off and no wait: a pass takes as long as its picture. Over the recorded game (one game from
  the start to the win, 32,057 passes): 3.9 to 20.5 frames, 5 % under 5.6, median 7.5, 95 % under 11.1.
- observed: 0x9CF1 moves the worm, 0xD438 the rest, 0xAAF3 makes the drawing list, 0xEAA9 clears the picture at 0xF000 (sound, period 0x8056), 0xB2F4 draws,
  0xE9E8 copies to the screen (sound, period 0x8055, tune at 0xE4AE).
- observed: 0xCE0A draws the map, all of it again when the worm enters another part of the board or a spindle is taken: up to 517 lines at 3.5 MHz.
- observed: the drawing list at 0xEB7E has no limit of its own: past 0xED2D with 17 objects on the board. Nothing between it and the stack is free.
- observed: 0x7C13 looks at the keys (table 0x7BE0) into 0x8057: bit 0 right, 1 left, 2 faster, 3 slower, 4 halt ("bouncer" on the redefine screen), 5 blaster, 6 burper, 7 quit.
- observed: the bugs on the worm's four parts are counts at 0x7F5A, 0x7F6A, 0x7F7A, 0x7F8A; 0x77A7 ends the game when all four have one. A part with more than one passes one on.
- observed: of the ROM only the letters matter (0x3D00, read at 0xE9CA). The drawing also reads the ROM's first rows, past its picture's end (0x0002 at 0xB91A), and does nothing with them:
  with every ROM byte 0x0000-0x3CFF another one the original plays the recorded game the same (32,055 passes: all memory, sounds, registers).
- inferred: the death and win scenes (0x7860, 0x78C9) have a drawing loop and a tune of their own, and play as on the tape.
- unknown: nothing the design needs.

## Patch plan (STANDARD 4-5)
- Routine 0xB2F4: back buffer writer. Evidence: 0xB6D5 `LD (HL),A`: a line's pixels into the picture at 0xF000 (its loops change their own instructions; this is one of them)
- Routine 0xE9E8: screen copier. Evidence: 0xEA34 `LD (HL),E`, HL from 0x4000, the bytes popped from 0xF000
- Routine 0xEAA9: erase. Evidence: 0xEABC `PUSH DE` with DE = 0xFFFF, down from 0x0000 (0xF000-0xFFFF)
- Chosen: patch.inbetween-views (updates of 4 to 20 frames, no frame wait; a camera of a few words), patch.steady-busy-scenes (the loop is not tied to the interrupt; its busy passes are
  drawing). Rejected: patch.pace-limiter (with no option on nothing runs faster than the original, so nothing has to wait), patch.figure-glide (the figures are lines in perspective, no
  sprites), patch.clean-scenery and patch.pixel-ownership (black on one colour: no clash).
- See-through effect: no: shapes in black on one colour, no figure is a sprite; the survey's candidate, 0xCE73, draws the map's lines
- Player colour: none: the worm is drawn in black on the picture's one colour, bright green, as in the original
- Player figure: not told: the worm is lines in perspective, another shape in every picture
- Figure outline: none: no figure is a sprite
- Clean scenery: not: the picture's 512 cells are one colour, nothing to clean
- Figure mask: none
- With no option on, every hook goes straight on to the game's own routine at 3.5 MHz: about 1,070 T-states a pass more than the original.
- "Enhanced speed" (and the lines that include it): the six drawing calls and the map run at 28 MHz; the clear and the copy at 3.5 MHz while they make a sound.
  `s_show` copies the picture 6 frames after the last one ("Harder: faster game": 5), as the beam leaves it. The clock is the Next's video line, read at least once a frame.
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
  are in game code that no longer runs (0x7C48, 0xD340), as are the options' bytes and the way in of the G+H menu (0x7C2D). An option is on when its byte is 0.
- Controls: Q A O P SPACE as before, burper M, halt ENTER, quit X (the original's 1, H and G: G and H are the menu's), the cursor keys, a pad's buttons. A quit needs the key held.
- Short taps: with every line off a tap between two looks of the game is missed, as in the original (owner, 2026-12-29: it stays so); with a steady pace it counts.
- SD save: not added: the game has no save. 0xEC5B with 0xFA6B is the program that made the tape (it saves the 49,000 bytes from 0x4000), left in memory that the drawing list and the picture are written over; nothing in the game calls it.
- Options: `CHEATS` and `TOGGLES` in nexclash/fat_worm.py.
- Blitter evaluation: used: plain zxnDMA (2 + 2 cycles, port 0x6B) for the page copies of Enhanced scrolling, always at 28 MHz: 12,660 bytes a pass of 6 frames, 2,110 a frame, the largest block
  8,192 bytes in 23 lines (LDIR: 96 lines). No DDMA command, so no core gate and no option without it. Not used for a picture to the screen: 128 rows of 32 bytes to
  addresses in the screen's order, by the CPU in 39 lines (48 on core 3.02.05), always ahead of the beam. candidate: that copy by 2D transfers on core 3.03, about 25 lines a picture less; not built.

## Approved defaults
- Default 1, 3, 5: not covered: no figure is a sprite. The whole picture is lines drawn in perspective, black on bright green; the options change when and how often it is drawn.
- Default 2: met: the picture, the map, the counters and all text stay the game's own ULA output.
- Default 4: met: the original's colours, the same in every cell at every pass (Results).

## Pacing measurement
- Pace start: 60-70:0; 160-170:0
- Pace pass: 0x7638
- Pace keys: K:Q,K:O,K:P,K:SPACE
- Every line off, OverSpec against a 48K, 18 scenes, 766 passes: +0.15 % (a scene +0.07 to +0.27 %). On the simulator, every pass: +0.20 %, the most +0.35 %.
- Enhanced speed, OverSpec, 600 frames in each of 18 scenes, the five heaviest of the recording among them: every picture of the loop 6
  frames after the last, none late; with "Harder: faster game" 5. Each copy starts within half a line of the same place in the frame; in 4 of the 36 runs within one line.
- Enhanced scrolling, OverSpec, 18 scenes, 600 frames each, faster and the blaster held (a sound in half of the passes; in the recording 8 %): every step 6 frames after the last. Core 3.03.03:
  16.0 to 25.0 pictures a second, 25.0 in ten scenes; core 3.02.05: 14.2 to 25.0. With the faster game (3.03.03) every step 5 frames, 14.4 to 29.4. No copy meets the beam.

## Dependency investigation
- Nothing the game reads changes: at the end of every pass all its memory is the original's (Results), the drawing list and the picture's buffer too.
- Registers at the loop's top: with every line off all but R are the original's. With a line on the others may differ: they are left by 0xCE0A's hook, and the game loads each
  before it reads it (`tools/deadcheck.py`, 1,500 frames, each of the two Enhanced builds: PASS at 0x7691).
- Nothing of the game writes to the hooks' page (0x2000-0x3FFF): the original over the whole recorded game, on a machine whose low memory can be written, writes
  only 0x0000 and 0x0001 (every pass), 0x0020 and 0x0040, where the ROM still is; the build in 18,000 frames of play in OverSpec, nothing.

## Results
- Real Next, 2026-12-29, Jon: test patch 0.1 (.nxc MD5 9a02c8eaf12412d641adf3d81c965c60: the steady 6-frame pace and the new keys), "it looks good"; then 0.2
  (.nxc MD5 f0d1fb682db19ee1f732f2c302cec618, these engine bytes), approved for release. Not point by point: the pad, the sounds, each option and each cheat are not claimed on hardware.
- The whole recorded game, side by side, the player's own controls, five ways (every line off; Enhanced speed; Enhanced scrolling; Harder: faster game; the last two
  together): 257,912 frames, 32,055 passes (all but the last two, after the disk is taken), 2,521 with sound: IDENTICAL five times: all memory, the speaker's values, the
  registers (with a line on SP alone), the pages and the speed put back, and with a steady pace every picture 6 frames (faster game 5) after the last. 10 of 10 planted faults caught.
- Visible colour: method: all 768 colour cells of the screen at the end of every pass, the build's against the original's, five ways; cells checked: 123,091,200; cells unlike the original's: 0; the
  original had 0 cells of the picture in another colour than its one, black on bright green (nothing drawn there writes a colour cell; the map and the counters below have colours, the same in both).
- Enhanced scrolling, the time of core 3.02 (a clock more for each memory read): 63,291 of 64,110 possible pictures shown, 122 of them a frame later than made for; with
  the faster game 60,881, 66 late. Each is, pixel for pixel, the picture of an independent model (`Drawing`); none is over 300 pixels further from its nearer
  neighbour than the two neighbours are from each other. Random bytes in the extra pages at the start change nothing (four stretches of 600 passes).
- Sound, OverSpec against a 48K, four scenes, 638 gaps between changes, five ways: as many changes, the same levels; a whole sound -0.9 to +1.2 % as long.
- Each line of the menu seen to do what it says, from the patch's own menu; the bugs' lines in all 64 cases, five times.
- G+H (the cheats and the two Enhanced lines): five starts, both orders, every line on and off again; 0x50 = 0xFF and 0x51 = 0x16 in 300 of 300 passes at the hook.
- The redefine screen: eight new keys, all played with; its key repeat is the original's.
- Outputs of `auto`: fat_worm.nex (plain) fdc7387c9337d8bc8e20bf0482ef22f6; fat_worm_sprites.nex e6ebeb31a6d2cea876f46631c242e33c; one byte each from it: Enhanced speed 0f0f23f15c40c6056d972599ad168892,
  Enhanced scrolling 1ff1c63cbe5ea5b4be1f5d776fcabaae, Let go to brake 0e04d6e9ed6d8f4967ef93db34f80277. Without the code for NEXLOAD (`build()`): 45b489b3513c33f3f7e942d97f61524a, the build in 0.2.

## Hardware checklist
Build: the released patch, from the NexClash menu.
1. Every line off: it plays as the original, as fast and as slow.
2. Enhanced speed: the same speed in empty and full scenes. Enhanced scrolling: smooth turning and walking, no torn picture, no stray lines.
3. The sounds (blaster, burper, spindle) with each of the two on and off: the original's pitch.
4. Keys Q A O P SPACE, M, ENTER, X; the cursor keys; a pad: title, notice, play, halt.
5. G+H in play, each line on and off; the game goes on where it was.

## Lessons
- [kb lesson.inbetween-pictures-by-the-games-own-drawing] worked: the game's own list, clear and draw routines run again on copies of the 8K pages they write, with the places half way; no new
  renderer, and every such picture could be compared with a model made from the original's memory.
- [kb lesson.nexload-boot-check] failed: no check of 0.1 and 0.2 started the build the way NEXLOAD leaves 0x5B00-0x5BFF; `auto`'s boot with NEXLOAD's own showed 256 bytes of wall patterns lost.
- [local: at the hooks' place in memory; cost not measured; a scan of what stayed zero was taken for a limit] failed: hooks put in RAM that a recording left at
  zero. A list without a limit reached them in play the recording never had. Read the code that fills a list for its limit.
- [local: at lockstep; cost not measured; the compare left out the hooks' own memory] failed: the game's writes over the hooks were not seen. Compare the
  original's writes there too.
- [local: at the pace check; cost not measured; the times of whole seconds hid it] failed: a line clock lost a frame when a rare call (the map, 0.8 % of the
  passes) took more than a frame between two readings. A memory compare does not see time: log the time of every picture in the heaviest passes.
- [local: at the cheats; cost not measured; the trial counted deaths only] failed: "three bugs kill" by changing a count from 4 to 3 gave more deaths, and still
  let four bugs live. Try every case of a rule, not the total.
- [local: at the in-between pictures; cost 2 rounds; seen in three pictures of 63,000 by the model] failed: the second picture was made from the pages as the step's own
  drawing had left them, and the drawing advances counters. Keep the state from before the drawing for every picture made after it.
- [local: at the DMA copies; cost not measured; every emulator copied right] failed: one start-up copy ran at 3.5 MHz, which core 3.02.00 gets wrong (TECHNIQUES 1.0). The model
  machine now refuses such a copy.
- [kb lesson.negative-control-must-reach-path] failed: a fault that took out a write whose byte was already right changed nothing, and the check rightly did not see it (18 minutes).
  A planted fault has to change what is played.

## Friction
- reuse: [none: `stretch` (two machines, one with the Next's video line, pages, speed and DMA, a pass at a time from a list of controls) is general, but its stops and its picture model are this game's]
- retries: [local: found and cured in this build] no counted run was lost, but the check of this page refused the form of the lessons and of this section several times: five faults at first, four new ones at its next check.
- environment: [local: the variable is named in the start-up notes] a rehearsal of the stamp failed as if the ROM paths were wrong; the cause was `NEXCLASH_NEXT_ROM` not set. The machine was under other load; the checks ran in parts.
- hand-rolled: [local: this game's passes are uneven] the pace of every picture was logged by hand in OverSpec: the toolkit's meter reads one pass address and not each copy to the screen.
- scratch: [none: the scripts of the emulator checks stay with the project's intake folder; no other game's question is in them]

## Technique use
- patch.inbetween-views: used: pictures between two steps, drawn by the game's own routines instead of a faster renderer
- patch.steady-busy-scenes: used: the option of one length for every pass; made by a wait on the video line, not by the library's bank of time

## Lesson use
- lesson.nexload-boot-check: helped: it found the lost wall patterns
- lesson.prove-free-memory-by-access-scan: used: what is read before it is written decided where the plain build's start-up code goes
- lesson.new-features-are-told-from-the-notes: used: the four lines above

## Stage log
- 2026-12-29 test patches 0.1 and 0.2 (stages 0 to 2, made without the stage runner); 0.2 played on a real Next.
- 2026-12-29 stage 3 (sites table, contract checks, record, the one full verification stamped).
