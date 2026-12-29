# Carlos Sainz - Campeonato del Mundo de Rallies (48K, top-down rally driving over a scrolling isometric map)

Techniques: `patch.inbetween-views`, `patch.pace-limiter`, `patch.preserve-r`

## Next session
Stage: B2 passed, beta (default build a7eda7b2; two builds that passed before it, a76846e1 and af64e416, are withdrawn: Lessons). Independent test passed on two emulators. Next: a board test of the default build and of its option; the owner's look; B3 is optional.

## New features
- New feature: Smooth road, a new view every frame

## Snapshot and start (0b)
48K; PC 65021 (0xFDFD); IM 2, DI, I = 0xFE; up to 26 bytes below the interrupted SP; border 0. Plain: carlos_sainz.nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 138/173 chunks of Carlos Sainz - Campeonato del Mundo de Rallies (1990)(Zigurat)(48K-128K)(ES).tzx in the recording's start RAM (80%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
- Moving figures: yes (preview.png: the car over a scrolling road map in the left window). GATE: CHECK - 1 CALL site to a screen writer never reached (open call below; attribute-only). Clash NONE (0.1% of frames): no-clash route, any gain is smoothness.
- Snapshot code: one executed byte differs from the tape's own snapshot, 0xAB42 (the BIT n operand that 0xAB3E writes each time): a variable, not a patch.
- Gameplay reached: yes (stage driving in the recording and from the start keys).
- Open call 53314 -> 43072 (0xD042 -> 0xA840): none. attribute-only: draws no pixels; no machine search reached it. Disposition: fallback: runs unchanged; it only writes attributes (0xA87E LD (HL),7) and the build moves no screen write but the road window's copy
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: copier 0xAB4D (entry JP 0xADDF) writes 89% of pixel bytes by LDI runs from 0xAF40-0xBE3F (and 0xBE80-0xBF7F); 0xC02F shifted plotter (45771 calls, 12 CALL sites); 0xA886 (32 pixel bytes a call, reads 0xA880-0xA8BF); 0xA840 attribute writer; 0xA7EC full-screen copier for panels.
- observed: IM 2, I=0xFE -> 0xFDFD -> 0xC0F2, 15781 interrupts in 16006 frames; SP near 0x5FA9. LD A,R random at 0x8C67, 0x8C76, 0x8E79, 0xC96C, 0xC996. 53 self-modified bytes, 1 opcode (0xAB42). Printer buffer not touched in the frames replayed.
- observed: Start from the recording's first snapshot (main menu): 1 then 1 then SPACE reaches the stage (simulator); Q accelerates. The recording opens the controls menu and redefines keys before driving.
- inferred: the car is the player; it and the roadside objects are composed into the back buffer at 0xAF40 before 0xAB4D shows it; the play window is one light ink on black per stage.
- observed (A1): the car is drawn by 0x90ED through 0x9134 -> 0xAB4A; keys are read by 0xAB2A from the table 0xAB0A fills (keyboard and port 31); no frame wait in the loop.

## Patch plan (STANDARD 4-5)
- Route (changed at B1, 2026-12-23; the A1 design had the car, people and bird as sprites, and the smooth road as an option): no sprites. The road window has one ink on black in every cell, figures included (clash in 0.1% of frames, none in the window), so a sprite would only recolour the car, which would jump as before. What the original lacks is movement: one view every 5 to 14 frames, up to 36 pixels sideways and 21 lines up or down at once. The default build shows a new view every frame between the game's own views, display only.
- The drive loop is 0x84B6-0x855A, one pass a view, no frame wait: keys (0xAB0A, 0xAB2A), logic, 0x9010 camera and 16 x 16 road tiles into the back buffer 0xAF40 (27 bytes x 144 lines), 0x8FAC the shadow, 0x90ED the car, 0x940E up to 12 objects (22-byte records at 0x96E7), 0x8544 CALL 0xAB4D copies 24 bytes x 128 lines to the screen. The clock on the panel counts passes, so a pass must keep its time.
- Routine 0xAC5E: figure plotter. Evidence: 0xADCE LD (HL),A
- Routine 0xAB6E: back buffer writer. Evidence: 0xAC0E LDI
- Routine 0xADDF: screen copier. Evidence: 0xADF3 LDI
- Routine 0xC02F: character printer. Evidence: 0xC068 LD (HL),A
- Routine 0xA840: attribute writer. Evidence: 0xA87E LD (HL),7
- Routine 0xA886: rectangle filler. Evidence: 0xA888 LD (HL),0
- See-through effect: no: the plotter clears under the figure first (0xADC8 AND (IY+0)), bodies are solid.
- Player figure: frame 9224, 116,42-176,63: the car, sprite 0-6 from 0x9134, the only figure the driving keys turn
- Design asks: effects, outlines, colour none, unconvertible
- Effects in this game: smoke and both shadows stay as the original, on the ULA.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Hook 0xFDFD (the IM 2 entry): the game's handler first, at the game's speed (sound, delay loops); then, at 28 MHz, the view drawn a frame ago to the screen, off the beam, and the next view drawn: 13 x 9 tiles by POP / LD (nn),HL, the figures through pictures shifted 0-7 pixels beforehand, the copy with BSLA for the last 0-7 pixels.
- Hook 0x851A (the road call): the road drawer's time is known (2 lengths), so timing it gives this machine's 28 MHz factor at every pass. Hook 0xAB4A (every figure): picture, turn and place noted. Hook 0x8544 (the copy): map window, camera and figures handed to the interrupt; then the wait for the original's time. The game still draws its own back buffer.
- Between view A and view B (M frames, normally the length of the pass) the camera and every figure move in M equal steps to the nearest pixel; the shadow and the car relative to the view, objects in the world, matched by record. Poses are A's in the first half, B's in the second. Step M is the game's own view exactly. No way between: a step of 64 pixels or more.
- The last view of a pass comes 4 frames (0.08 s) after the original's time: the next pass is worked out in that time. Steering is still SEEN earlier than in the original, because the view starts to move towards the new place before the original's jump (measured on an emulator: after 5.1 and 9.4 frames against 12.6 and 12.4).
- Hook 0x857E (the pause) and 0x8567 (after the last pass): the loop's own waits for a key, by their address only. After them the pass costs its time again from that moment, so that the keys are read as long after a wait as in the original. A pass begins inside a frame, where the original's would, not at the next frame's start.
- Hooks 0xCBE1 (message boxes), 0xCD77 and 0xCD85 (after a stage): the last view shown whole, the time the original took to come here waited for, the engine off, the game's speed back.
- Writers of the road window in play, whole recording (749,610 frames, 84 stages, 90,864 passes): the copy 0xADF3-0xAE21, and 0xA832 / 0xA836 once a stage (the window's colours). Before play and after it: 0xC068 (text), 0xA888 (clear), 0xA806 (panel picture), 0xCB63 (box).
- Chosen: patch.inbetween-views (hook.faster_than_original true: 0xADF3 LDI), patch.pace-limiter (the same), patch.preserve-r (exec.game_reads_r true: 0x8C67 LD A,R). Rejected: optimise.pattern-cache, patch.xor-overlay-keep-ula (no sprites: the masked plot 0xADC8 AND (IY+0) stays), patch.substep-updates (it changes how the game steps).
- Default 1: not covered: no clash, so no figure becomes a sprite; all are drawn again into the view by the engine.
- Default 2: met: the HUD, text and panels are the game's own writes, byte for byte (the memory compare at every hook covers screen and attributes outside the road window); the road stays on the ULA in the stage's own colours, drawn by the engine as the game draws it (Results: 500,976 views).
- Default 3: not covered: no sprites; the figures keep the game's order: shadow, car, objects.
- Default 4: not covered: no sprites; every figure keeps the stage's one ink and its own black lines.
- Default 5: not covered: no sprite is shown, so none is taken off. The road window stays as the original leaves it at a pause, a box and the end of a stage.
- Hide: none, the build shows no sprite: the figures are part of the picture in the road window, which stays until the game itself draws over it.
- Player colour: not changed: the car is drawn in the stage's ink as in the original.
- Figure outline: none: no sprites; the pictures have their own black edge.
- Paint: `NO_SPRITES` with `scenery_map` = the ULA colour cells.
- Clean scenery: not: the road window has one ink on black in every cell, there are no colour squares to remove.
- Smooth redesign: possible: the view is already drawn from the map at any pixel by code of its own; a coloured road would need Layer 2 and a tile sheet.
- How it scrolls: the whole window is redrawn at a new camera each pass, steps of 4 pixels sideways and 1 line up or down, 4 to 10 views a second (0xAB6E). The build moves it 1 pixel at a time, 50 a second.
- Map: 0x9A29 fetches 2 x 2 blocks of 12 x 8 tiles into 0xA229 (24 x 16 tile numbers) when the camera crosses a block; block numbers at 0x7B73, block list 0x9B3B; tile pictures 0x61A8 (32 bytes each, made at the start of a stage by 0xA762 / 0xA764). Nothing reads the picture back: 0x935D reads the ground under the wheels from the tile numbers.
- Pages: 24 code and state (slot 1), 26-27 tile columns, 28 buffer and view states, 40-55 figure pictures (made at start-up from the game's own memory); slots 4-7 change only inside the interrupt.
- Sound hangs on the interrupt (0xA8C6), timing on the drive loop's own work: no game wait.
- Controls: kept: the controls menu redefines every key and reads the Kempston port with the keys (0xAB1A IN A,(31)).
- Pace start: 40-44:1; 75-79:1; 110-114:SPACE; 145-149:SPACE; 180-184:SPACE
- Pace keys: Q
- Pace pass: 0x935D
- Pace note: the keys begin at frame 40 because the build makes its figure pictures first (0.45 s).
- Blitter evaluation: CPU: the copy is 3,072 bytes a frame in rows of 24, each byte shifted on the way, which no DMA does; the tiles are 117 blocks of 32 bytes, below the crossover.
- Speed revisit: 2026-12-23, pace 0.9944 (simulator; emulator 1.0261) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Divergence advisory: 2026-12-23 6 unknown of 152 divergence(s); first: divergence at pass 133, frame 558 not proven timing or fault: registers R differ at the return of hook 0xAB4A (at 0x9468): build R=0F, original R=2E (after an interrupt was taken inside a hook call (hook 0xAB4A): the original gets it as many T after the site, at most at the return); evidence {'byte'
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 0.99 (simulator; emulator 1.0261); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, f, g, h); c, d, e not applicable (a route with no sprites); 4 moments, pace 0.99 (simulator; emulator 1.0261); defer-to-owner (the owner may overturn it)

## Pacing measurement
- Original, lines of 224 T, half of the 48K's contention counted: road 819 (camera x even) or 1,475 (odd), copy 295; the rest of a pass is timed at 28 MHz and multiplied by the factor the road gives. A new map window adds about 1,050.
- JNext, 1,500 updates with random driving: 1.9% faster than the original over the run, quiet third 0.2% faster, busy third 3.8% faster. Simulator (no contention in its original): 0.98.
- New pictures: 743 in 799 frames against 208 in 785 for the original (which shows many of its copies half done).

## Dependency investigation
- Whole recording: nothing reads the back buffer 0xAF40-0xBE6F during play but the game's own plotter and copy. Outside play 0xC058 reads above it (the character printer's row table, 0xBE6F) and 0xA852 on the panels.
- The figure pictures (0xDCF4-0xF225) are only turned in place (0xC0B5); the tile pictures are written once a stage, before the first view.
- The game never waits for the interrupt; its handler touches only its own sound variables.

## Results
- Verify, the whole recording (749,610 frames, 84 stages, 90,864 passes; build af64e416): every hook equal in registers (R included), interrupts, memory and ports; 500,976 views equal pixel by pixel to the original's drawing rules, the last view of a pass equal to the original's own back buffer in 90,779 of 90,780 passes begun; 175 views put off a frame by a long sound. After it only the timing of the passes and the key waits were changed; the present build a7eda7b2: the first 120,000 frames (13 stages, 14,135 passes, 77,948 views), no difference. The one last view not drawn (frame 119,351): the player pressed a key 5 frames after the stage's last pass, at step 5 of 6; the build then puts the last view up at once (stop_cases).
- Keys, against the original with its contention: each reading comes within 0.5 of a frame of the original's (a stage's first passes, driving, after a pause, leaving a stage, the menu after it); the pause key tapped for 2 to 25 frames, and seven other keys at three lengths, end as in the original (drives on up to 7 frames, pauses again from 8).
- Made-up cases: 1,500 views (map edges, jumps, 14 figures partly outside), 68 copies begun at every part of the frame (none torn), 12 stops at a box or a stage's end.
- A second emulator, single frames at low speed: 236 changes of picture, none half old and half new; in the original 24 of 72 changes are caught half copied.
- Pause and leaving a stage, beside the original on a second emulator, every frame: the picture stands still in the pause, the drive goes on, and the last view stays until the game closes its blind over it.
- Divergence check, 1,502 frames, 760 passes: every difference proved timing but 6 of 152. Each of these has the same cause, named by the check itself (an interrupt point where the original has interrupts off: 0xAC8C, 0xADCB, 0xACDD, 0xAD7C, 0xAD21, 0xACD6, all inside the plotter 0xAC5E): the original draws an object between DI (0x9464) and EI (0x9468) and loses a frame's interrupt that falls there; the build takes it. What differs: R, and one more run of the sound handler (0xA8C0-0xA8C5, 0xA9A0-0xA9A3). The sound bytes are read only by the sound code (0xA8C6-0xAA41), so they cannot reach the game's state. R can: the game's next LD A,R (0x8C67, 0x8C76: which way a crash turns the car; 0x8E79, 0x8F56; the rivals' times in the menus) may draw another number, as it does in the original whenever an interrupt falls differently. Not proved: that such a number never matters.
- Look moment 1: build a7eda7b2: a straight road at 134: car, shadow, board, bushes and panel in the same places, no pixel differs from the original.
- Look moment 2: build a7eda7b2: the car turned across the road at 23, the REPSOL board behind it: no pixel differs.
- Look moment 3: build a7eda7b2: the car on the grass beside a tree and its black shadow, whole and in front as in the original: no pixel differs.
- Look moment 4: build a7eda7b2: the car up on the grass, its shadow beside it, the bird to the right: no pixel differs.
- Independent test of a7eda7b2 on two emulators, 2026-12-24: passed (pause, a key in the frame another is let go, leaving a stage; the road moves in 600 and 551 of 820 frames against 76 in the plain build; on one of them also the first passes, the finish of a stage, its tables and repair page, the second stage and the damage message; steering seen after 5.1 and 9.4 frames against 12.6 and 12.4).
- Known: the longest tap of the pause key that still drives on is 4 to 7 frames, in the original 4 to 11, both depending on the scene. The game's clock runs 3 percent fast on an emulator (1.030). Stages after the second were not reached in that test, and the sound was not judged.
- Not covered: a message box during a stage (0x8B69, 0x8DF6, 0x9495) is not in the recording: made-up stops, and the damage message seen once on one emulator, as in the plain build.

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [local: the A1 design took the sprite route by habit though its own survey said no clash] failed: the design made sprites the default and the smooth road an option; a picture of both beside the original showed at once that sprites change nothing the player misses.
- [local: the emulator's start keys, a fault of this game's notes only] failed: 0.5 to 2.6 s of set-up before the game made the emulator's start keys fall into nothing: 0 updates measured; run set-up at 28 MHz and start the keys later.
- [local: one signed range tested in two directions, in this game's own model] failed: a made-up pass with a step of exactly -64 pixels: the model and the hook took the partner of a figure from opposite sides.
- [local: this engine's own rule for a camera jump, found by made-up passes] failed: a jump of the camera left the old view up for good: the last step has to show view B itself, not A plus nothing. The recording never jumps.
- [local: the made-up cases of this engine now hold it (pause_case)] failed: the first build hung after a pause: the time spent waiting for a key was priced as the game's work and the wait for it never ended. The recording never pauses and no toolkit check does; found by pressing the pause key on an emulator beside the original.
- [kb lesson.keys-read-too-soon-after-shortened-work] failed: the build that passed B2 second (af64e416) could not leave the pause with the pause key: what followed the pause was made shorter, the keys were read again while the key was still down, and the game paused again. An independent tester found it; every check had passed, because none tapped a key.
- [kb lesson.pause-wraps-a-pace-clock] failed: the build that first passed B2 (a76846e1) could still hang, about once in 1,000 pauses longer than four seconds: the 16-bit line clock goes round, and a length below the road's own time became negative. Found by asking what the clock shows after a very long wait; every check had passed.
- [kb lesson.inbetween-views-in-the-interrupt] worked: views drawn in the interrupt from a copy of the pass's state, the game's own pass at 28 MHz beside it: a new view every frame.
- [kb lesson.known-routine-calibrates-28mhz] worked: the road drawer's time is known, so timing it gives this machine's 28 MHz factor at every pass.
- [local: reading order at design, nothing for a shared card] worked: reading the drive loop's CALL list once gave every draw step, its order and its share of the pass

## Friction
- reuse: [none: no model engine drew in the interrupt; the hook library's R and speed macros were used as they are]
- retries: [local: the R deltas of the hooks were set from the verify's own numbers, one run each]
- environment: [none: no workaround needed]
- hand-rolled: [none: the drawing model of the verify is this game's own]
- scratch: [none: scratch scripts stay outside the repository]

## Technique use
- patch.inbetween-views: used: views between two passes; here drawn in the interrupt, not in the pass.
- patch.pace-limiter: used: ORIGINAL per pass, the factor measured at every pass.
- patch.preserve-r: used: every hook and the interrupt leave R as the original.

## Lesson use
- lesson.jnext-28mhz-ratio-varies: used: the factor is measured, never fixed.
- lesson.pace-clock-race: used: line readings only with interrupts off.
- lesson.line-clock-frame-multiple: used: lines modulo a frame, each part under one frame.

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage 1 (design: car, people, bird as sprites; clean copy; smooth road as an option).
- 2026-12-23 stage B1 (route changed to no sprites and a new view every frame; B1 check passed, 5 of 5 negative controls).
- 2026-12-23 stage B2: PASS (the first counted check); look a, b, f, g, h pass, c-e do not apply (no sprites); pace 0.99 (simulator), 1.01 (emulator); whole recording verified.
- 2026-12-23 stage B2 (B1 and B2 in one session; the route changed from sprites to a new view every frame).
- 2026-12-23 back to B2: the build that passed could hang after a pause longer than four seconds (Lessons); rebuilt as af64e416, one test added where a pass is priced, 4,500 made-up lengths hold it.
- 2026-12-23 stage B2: PASS again on af64e416 (its first counted check): look a, b, f, g, h pass, c-e do not apply; pace 0.99 (simulator), 1.01 (emulator); whole recording verified on this build.
- 2026-12-24 back to B2: the independent test failed af64e416 (the pause key pauses again); the class repaired: every key reading as long after the last as in the original, held by key_cases (it fails on af64e416).
- 2026-12-24 stage B2: PASS on a7eda7b2 (its first counted check, after the independent test): look a, b, f, g, h pass, c-e do not apply; pace 0.99 (simulator), 1.03 (emulator).
