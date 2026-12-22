# Carlos Sainz - Campeonato del Mundo de Rallies (48K, top-down rally driving over a scrolling isometric map)

## Next session
Stage: A1 (design) closes with this check; B1 (the build) is open. Inputs: carlos_sainz.z80 sha256 ae2dcf2def39, carlos_sainz.rzx sha256 1b87368c42b9, 16006 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage B1).

## Snapshot and start (0b)
48K; PC 65021 (0xFDFD); IM 2, DI, I = 0xFE; up to 26 bytes below the interrupted SP; border 0. Plain: carlos_sainz.nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 138/173 chunks of Carlos Sainz - Campeonato del Mundo de Rallies (1990)(Zigurat)(48K-128K)(ES).tzx in the recording's start RAM (80%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
- Moving figures: yes (preview.png: the car over a scrolling road map in the left window). GATE: CHECK - 1 CALL site to a screen writer never reached (open call below; attribute-only). Clash NONE (0.1% of frames): no-clash route, any gain is smoothness.
- Snapshot code: one executed byte differs from the tape's own snapshot, 0xAB42 (the BIT n operand that 0xAB3E writes each time): a variable, not a patch.
- Gameplay reached: yes (stage driving in the recording and from the start keys).
- Open call 53314 -> 43072 (0xD042 -> 0xA840): none. attribute-only: draws no pixels; no machine search reached it. Disposition: not yet (stage B1)
- Machine-played calls: 1 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: copier 0xAB4D (entry JP 0xADDF) writes 89% of pixel bytes by LDI runs from 0xAF40-0xBE3F (and 0xBE80-0xBF7F); 0xC02F shifted plotter (45771 calls, 12 CALL sites); 0xA886 (32 pixel bytes a call, reads 0xA880-0xA8BF); 0xA840 attribute writer; 0xA7EC full-screen copier for panels.
- observed: IM 2, I=0xFE -> 0xFDFD -> 0xC0F2, 15781 interrupts in 16006 frames; SP near 0x5FA9. LD A,R random at 0x8C67, 0x8C76, 0x8E79, 0xC96C, 0xC996. 53 self-modified bytes, 1 opcode (0xAB42). Printer buffer not touched in the frames replayed.
- observed: Start from the recording's first snapshot (main menu): 1 then 1 then SPACE reaches the stage (simulator); Q accelerates. The recording opens the controls menu and redefines keys before driving.
- inferred: the car is the player; it and the roadside objects are composed into the back buffer at 0xAF40 before 0xAB4D shows it; the play window is one light ink on black per stage.
- observed (A1): the car is drawn by 0x90ED through 0x9134 -> 0xAB4A; keys are read by 0xAB2A from the table 0xAB0A fills (keyboard and port 31); no frame wait in the loop.

## Patch plan (STANDARD 4-5)
- Roles (read at A1): the drive loop is 0x84B6-0x855A, one pass a view, no frame wait. It reads 7 keys (0xAB0A, 0xAB2A), then logic, then draws into the back buffer 0xAF40 (27 bytes x 144 lines): 0x9010 moves the camera (0x8252 x, 0x8254 y) and draws the 16 x 16 road tiles (0xAB47, JP 0xAB6E: 177,000 T, or 324,000 T when x is odd and the whole buffer is moved half a byte); 0x8FAC the car's shadow; 0x90ED the car; 0x940E up to 12 objects (22-byte records at 0x96E7); 0x8544 CALL 0xAB4D copies the window, 24 bytes x 128 lines, to the screen (63,000 T, seen being drawn). A pass is 7 to 9 frames.
- Every figure goes through one masked cell plotter, 0xAB4A (JP 0xAC5E): (0x6148) = graphic, (0x6146) = x from the camera in units of 4 pixels, (0x6144) = y from the camera in lines. Two sites: 0x9134 (shadow, then car; sprite number at 0x8251) and 0x9465 (objects, IX = record, IX+8 = sprite number).
- Sprite table 0xECE2, 2 bytes a sprite (bit 0 of the pointer = turned left/right in place by 0xC0B5); graphic: height, bytes a row, then rows of picture bytes and mask bytes. 0-6 car (7 views, turned for 12 directions, largest 64 x 30), 7-13 car shadow, 14 15 bird, 16 bird shadow, 17-19 smoke, 20-24 people on the road, 25 a banner 80 x 60. Picture bit 1 = the stage's ink (light), 0 with mask 0 = black. Trees and signs are road tiles, always under the car.
- Routine 0xAC5E: figure plotter. Evidence: 0xADCE LD (HL),A
- Routine 0xAB6E: back buffer writer. Evidence: 0xAC0E LDI
- Routine 0xADDF: screen copier. Evidence: 0xADF3 LDI
- Routine 0xC02F: character printer. Evidence: 0xC068 LD (HL),A
- Routine 0xA840: attribute writer. Evidence: 0xA87E LD (HL),7
- Routine 0xA886: rectangle filler. Evidence: 0xA888 LD (HL),0
- Design, step 1 (the default build): the car, the people and the bird become sprites. Their graphics (sprites 0-6, 14, 15, 20-24) are blanked in the file, picture bytes 0 and mask bytes 255, so 0xAC5E and the turning routine 0xC0B5 do the same work in the same time and leave the road clean; the pictures from the user's file become at most 54 fixed 16 x 16 patterns (car 46, people 5, bird 3), turned with the sprite's own mirror bit.
- Hook e_car at 0x9134 (JP 0xAB4A): with sprite number 0-6 keeps number, turn and place; 7-13 (shadow) passes through. Hook e_obj at 0x9465 (CALL 0xAB4A, interrupts off there): the same for numbers 14, 15, 20-24, others pass. Place on screen: x = 8 + 4 * ((0x6146) - camera part taken in 0xAC7B), y = 8 + (0x6144) - (0xAE4F); clip window x 8-199, y 8-135.
- Hook e_show at 0x8544 and 0x9230 (CALL 0xAB4D): waits until the beam has left the window, runs the copy at 28 MHz (about 35 lines) and writes the sprites' attributes in the same border, then waits until the original's 63,000 T have passed. Road and car change together and the visible top-to-bottom redraw goes.
- Design, step 2 (smooth road, an NXC option, off until its pace is proved): 0x851A-0x8543 runs at 28 MHz in a pace window; the freed 4 to 6 frames show in-between views, drawn with the game's own 0xAB47 from the old camera to the new one, sprites placed in between; the last view is the game's own at the original's time. Game logic still runs once a pass. Off over a restart, a crash turn or a camera step above 16 units.
- Chosen: patch.pace-limiter (hook.faster_than_original true: 0xADF3 LDI, the copy's 128 x 24 bytes run at 28 MHz in e_show). patch.preserve-r (exec.game_reads_r true: 0x8C67 LD A,R). For step 2 only: patch.inbetween-views (same predicate). Rejected: optimise.pattern-cache (54 fixed patterns, under 64); patch.xor-overlay-keep-ula (masked plot: 0xADC8 AND (IY+0)); patch.substep-updates (it changes how the game steps: the option above keeps the game's own steps).
- Blitter evaluation: not used in step 1 because the one large copy (24 bytes x 128 lines with 3 skipped and a screen address table, 0xADE8 LD E,(IX+0)) fits the border on the CPU at 28 MHz; step 2 measures a DDMA line copy again (docs/DDMA.md), with the CPU copy as fallback.
- See-through effect: no: the plotter clears under the figure first (0xADC8 AND (IY+0)), bodies are solid.
- Default 1: every figure a sprite from both plotter sites: car, people, bird. Kept on the ULA: both shadows, smoke (effects), the banner.
- Default 2: the road, HUD, text and panels stay on the ULA.
- Default 3: depth: as drawn: car over road and shadow, then objects over the car in record order (bird first, people last). Smoke, which stays on the ULA, shows behind the car; it starts behind the car's tail.
- Default 4: colour: one fixed colour per figure type, chosen once: car (the player) dark white, people bright yellow, bird bright white; the figures' own black lines stay black. The original draws all of them in the stage's one ink.
- Default 5: sprites off outside the drive loop: e_off at 0xAAE5 (the wait for a key after a stage ends, also the pause at 0x857E and the messages at 0x948F and 0x8DF0) and at 0x84AA before a stage's panel is drawn.
- Player colour: dark white (the default), other choices shown in the picture sheet.
- Player figure: frame 9224, 116,42-176,63: the car, sprite 0-6 from 0x9134, the only figure the driving keys turn
- Figure outline: shape: black, 1 pixel, up/down/left/right only: the car's, people's and bird's graphics have their own black edge (picture 0, mask 0); B1 adds black only where a light pixel touches the outside, never a second ring.
- Figure holes: the gaps between arms and legs of the people have mask 255 and stay open; the car has none.
- Paint names: car, people, bird.
- Scenery hook: an empty stub in e_show before the copy (back buffer complete, camera known), for painted road tiles later.
- Controls: kept: the controls menu redefines every key and reads the Kempston port with the keys (0xAB1A IN A,(31) into the key table's ninth row).
- Pace start: 1 then 1 then SPACE then SPACE then SPACE
- Pace keys: Q
- Pace pass: 0xAB2A
- Pace: 0xAB2A runs exactly 7 times a pass (742 calls for 105 passes in 900 frames), so it is even enough for the meter where 0xAB4D is too rare; target 1.00, floor 0.96. Step 1 adds only the wait for the border: up to one frame in 7 to 9, so e_show must take it back from its own window (63,000 T original, about 8,000 T at 28 MHz); what is still short goes into patch.pace-limiter's debt.
- Design asks: effects, outlines, colour none, unconvertible
- Effects in this game: smoke and both shadows stay as the original, on the ULA.
- Open call 0xD042 -> 0xA840: attributes only, no figure; B1 states it runs unchanged.
- Risk: slots 2-7 are all used by the game and its handler, slots 0 and 1 are not touched by the handler: the hook page goes there, with a check that no ROM routine runs in the drive loop; the sound handler (0xC0F2) has delay loops and must stay at 3.5 MHz; step 2 is the large part of the work.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [none: intake only, the printed steps ran as written] failed: none
- [local: a design idea not yet proved by a build, so no shared card is changed here] worked: reading the drive loop's CALL list once gave every draw step, its order and its share of the pass

## Friction
- reuse: [none: intake only]
- retries: [none: no attempt lost]
- environment: [none: no workaround needed]
- hand-rolled: [none: intake only]
- scratch: [none: no scratch scripts kept]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read at intake]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage 1 (design: car, people, bird as sprites; clean copy; smooth road as an option).
