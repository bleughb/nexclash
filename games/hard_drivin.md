# Hard Drivin' (Domark / Binary Design, 1989; 128K tape)

## Next session
Stage: route 2a phase 2 (exact render speedups) + N ladder 5 / 4 / 2 / 1 (rung 10 off; "N ladder")    State: both routes stamped verified; hardware: route 1 plays like the original; route 2a "plays much better" (test 2); phase 1 build (test 3, 2026-11-24, core 3.03): "new builds work great on hardware" (user)
Techniques: `patch.substep-updates`, `patch.inbetween-views`, `detect.pacing-structure`, `patch.pace-limiter`, `patch.restore-speed`, `patch.whole-altrom-image`, `verify.update-locked-pace`
Inputs: specnext/reference/hard_drivin: hard_drivin.z80 (MD5 18809405, snapshot 0 of hard_drivin.rzx), hard_drivin.rzx (MD5 c649e04c, 22,116 frames), hard_drivin_loading.scr; from the tape hd.tap (MD5 02e1f96c; .tzx 61f7d04c, .dsk [a] 43a6bc4c). Game data: never in this repo.
Branch: hard-drivin-phase2    Commit: the ladder + phase 2 (main session reviews)
Engine: nexclash/hard_drivin.py: route 1 (HDPatch, Next, verify, unit_tests, negative_patches), route 2a (StepsPatch,
  Spec, NextSteps, verify_steps, unit_tests_steps, steps_negatives), auto, boot_problems; asm/hard_drivin_hooks.asm +
  hard_drivin_wset.inc -> docs/profiles/hard_drivin.json; asm/hard_drivin_steps.asm -> hard_drivin_steps.json.
  Builds: hard_drivin.nex (plain, tail 0x6C00) d74f75e6, hard_drivin_smooth.nex 9fb23f8e (both unchanged by phase
  1), hard_drivin_steps.nex (default) eda76a4b (1.1; phase 2 51cdf766, ladder 182484d7); with the loading
  screen hard_drivin_steps_loading.nex b5cb9d1e, hard_drivin_smooth_loading.nex f789a1c7; the .nxc = steps +
  screen, toggle "Original time steps" = smooth + screen, 5 trainers (sections "Loading screen" and "Trainers").
Checks: phase 2: `auto --quick 2000` PASSED (49 / 49 negatives); stamped selftest PASSED (whole
  RZX: steps 9,330 cases = 1,555 x adaptive / N = 1 / 2 / 4 / 5 / 10, 0 fail; pace 10.00 / 10.02 / 10.70).
  Earlier: ladder, phase 1, core 3.03 stamped selftests PASSED.
Pending user answers: none
Start with: hardware test 5 (phase 2, rung 10 off), the .nxc 1.1 and its test, then "Further work"
  (board K, easy-steering cheat, span fill / E2). Route 2b only if wanted.
Pending: owner: test 5; a board K reading; N = 10 back (N10_ON) once the render is cheaper.
Open: route 1: the first calibration interrupt's extra ~574 T (0.06 %), sub-unit angle interpolation. Both: R not
  preserved (patch.preserve-r: the verify excludes R; no consumer found, not proven). Route 2a: model f28 1.0 (core 3.03;
  1.2 = JNext / 3.02); the time-out path is the recorded u554 + synthetic states only. K on the board unmeasured. Ladder (rung 10
  off): JNext 6 / 863 updates over 10.3 frames, worst 11.7 (section "N ladder").

## New features
- New feature: Smoother 3D view, 2 to 4 times the pictures

## Facts
- Tape (.tap = .tzx data): BASIC `HD 128K`, code 100 @ 30000, 5,000 @ 32960, 200 @ 43616, BASIC, one 41,400-byte block @ 24000. Single load.
- Snapshot: 128K, 7FFD 0x13 (ROM 1, bank 3 at C000), IM 2, I = 0xC1, vector table 0xC100 -> handler 0xC0C0 (CALL 0xC261 / EI / RET), SP 0xFFFA. Starts on the title screen.
- Interrupts mostly off in play: 742 accepted in 15,001 frames. The handler pages 7FFD (0xCD87/0xCD8A), uses EXX and AF'.
- 3D view: drawn into a back buffer at 0x8000-0x8FFF (write-first), copied to the screen's top 4K (0x4000-0x4FFF) by 0xDC45 (called from 0xDC37; 1,057 copies in 15,001 frames = one view every ~14 frames, ~3.5 a second). Dashboard needles and lamps: 0xE3AF / 0xE3D6 (16-byte plots), attributes 0xF228 / 0xF219.
- Look: the view is monochrome green (ink/paper attributes), the dashboard in fixed colours. No figure clash of the usual kind.
- Plain conversion: the survey's automatic tail fails (SP in the top 16K); `convert --tail 0x6C00` works: 0x6B53-0x6D5F untouched over all 22,116 frames.
- Options menu: 1 keyboard, 2 Kempston, 3 Fuller, 4 Interface 2, 5 cursor; SPACE centres steering, 0 aborts replay or off-road.

## Decision (user, 2026-11-22)
- Route: "Smoother 3D view" (Castle Master's M3 route): updates keep the original's real-time rate (pace
  ORIGINAL, per update); the renderer runs at 28 MHz and the freed time draws in-between views (display only).
  Rejected: plain only. Not now: coloured scenery (a later switchable extra).

## Feasibility (PLAYBOOK 3d; one-off probes, first 3,000-6,000 frames)
### Pacing measurement
- No frame wait; DI for most of play (detect.pacing-structure, observed). Main loop 0x9E34 (body to 0x9E88, JR back at
  0x9E32): logic + render 0x9EA9 (from 0x9E54) + lap clock 0xA38A + view copy 0xDC37 (from 0x9E6B). Update 7-21
  frames (median 13): busy scenes run slower in game time, as in the original.
- The lap clock counts 5 updates a clock second (no real-time clock); the ISR (0xC261, IM 2) is sound only. So a
  faster update = a faster game: the update's original time must be kept.
- Cost per update (229 updates): render 87 % (845k T), copy 6 % (62k T), the rest ~6 %. Camera: x, y, z words at
  43400 / 43402 / 43404, orientation 43407-43409.
### Dependency investigation
- 23 addresses the render leaves are read later by logic (camera copy 43373-43379, 0x918E, 0x91CC-D, 0x951E, list
  0xF02C-0xF03B): the real render runs last on the genuine pages; extra renders only on scratch pages.

## Build (stage 2, route 1 as built)
- Sites 0x9E54 (render), 0x9E6B (copy), 0xD6FE (the line clock's tick); hook page 36 in slot 1 during hooks; trampolines
  at 0x3870 in the alt ROM image (bank 12). The render is a pure function of camera + world; It POPs ROM bytes as data (SP pages 0x00-0x16), no DI / EI. Sound: 0xEA60 per update (bank 3).
- Per update: the real render first, then in-between views on scratch pages 38-41 with the camera interpolated, each
  copied in lines 128-262 (no tear); window = K x the real render's 28 MHz lines, debt carried. K measured at run time by
  a 3.5 MHz calibration render (IM 2 through the hook page, pushes repaired, a hit push abandons it); JNext K 6.17-6.28 depending on the scene (contention share)
  (6.6-7.0 = TECHNIQUES' core 3.02.00 copy loops; on core 3.03 expect K ~8). JNext pace vs plain: -4 frames / 178 updates.

## Stage log
- 2026-11-22: stage 0-1. 2026-11-23: route 1 stages 2-3; route 2 probes, build 2a, move-in, screen, trainers, .nxc.
  2026-11-24: phase 1, core 3.03, investigations, hardware test 3, N ladder, phase 2. 2026-11-28: LD A,I read twice.

## Technique use
- detect.pacing-structure: helped (no frame wait, 7-21 frame updates, the lap clock counts updates)
- patch.inbetween-views: helped: route 1; corrected: K measured at run time, scratch copies of the game's pages instead of Layer 2 banks
- patch.pace-limiter: used: route 1 ORIGINAL per update; route 2a REAL TIME (3,110 lines an update, line clock)
- patch.restore-speed: used: hlib_speed in every hook
- patch.whole-altrom-image: used: Sinclair's ROM 1 + trampolines at 0x3870 (bank 12), both routes
- verify.update-locked-pace: used: JNext pace log vs the plain build, 178 updates
- patch.preserve-r: no help: not applied; the verify excludes R (no consumer found, not proven)
- patch.loader-screen-from-game-file: no help: the .z80 holds no screen; staged and carried as SCR1
- patch.substep-updates: helped: written from route 2a (candidate card); phase 1 amended it (held keys, heading blend)
- optimise.layer2-renderer-speed: no help: its DMA / MUL / divide advice applied by hand to the ULA render (exact hooks)

## Lesson use
- lesson.mul-replaces-shift-add-exactly: used: phase 2's clip multiply CEF2 on MUL, unit-tested against the original (40,289 pairs)
- lesson.7ffd-write-maps-rom-over-slot-1: used: the hook page mapped again after the game's 7FFD writes, unchanged in phase 2

## Lessons
- [kb lesson.reference-model-shares-the-gap] failed (demonstrated): the lap time ran once a sub-step in the build and in its Spec; found by reading the original's counters, proven by the recording's next entry
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [kb lesson.jnext-28mhz-ratio-varies: K 6.17-6.28 by scene in JNext] observed: the render's 3.5 MHz : 28 MHz ratio moves with the scene's contention share; a fixed K lagged, the latest calibration sample tracks it.
- [kb lesson.runtime-k-calibration: a 3.5 MHz re-render on scratch pages measures K] demonstrated: calibration render with IM 2 through the hook page, kept samples -0.14 .. +0.43 % of the original render's time over the whole RZX.
- [kb lesson.sp-as-data-pointer: an interrupt push lands in the render's SP-walked data] demonstrated: the render POPs object lists and ROM bytes, so the calibration handler must put the 2 pushed bytes back from genuine memory.
- [kb lesson.interrupt-push-in-write-set-abandon: a hit push cannot be repaired] demonstrated: u605: a push in the write set (0x9C39) was flagged but repaired stale, the render ran away; abandon, drop the sample.
- [kb lesson.negative-control-phase-sweep: sweep the start line for interrupt-timed faults] demonstrated: the push-repair control was missed on 6 states at their own start line and caught once the start line swept the frame.
- [kb lesson.skoolkit-write-guards-below-4000: the reference re-render ran away] observed: stock SkoolKit dropped the hook page's writes below 0x4000; dizzy6._rw_simulator keeps them.
- [kb lesson.nexload-printer-buffer: 256 bytes differ when booted as NEXLOAD] observed: only 0x5B00-0x5BFF and the tail; neither is read before written.
- [kb lesson.rebuild-without-recording-must-pass: a FAILED auto skips later steps] observed: auto returned FAILED, so the automap_off entry was not added (MD5s differed).
- [kb lesson.asm2profile-key-prefix: SAVEBIN names] observed: asm2profile takes the key from the SAVEBIN name to the first underscore: hdrivin_page.bin.
- [kb lesson.7ffd-write-maps-rom-over-slot-1: the update's 7FFD writes unmapped the hook page] observed (JNext, now modelled): a write to 7FFD sets MMU slots 0-1 back to ROM; site 0x9E88 maps the page again.
- [card patch.substep-updates §Failure lookup] demonstrated: the steering-clamp mutant passed every recorded state (a later overflow resets it to 120.0); caught with the clamp on the last sub-step.
- [card patch.substep-updates §Verification] demonstrated: spec.py, host model, mutants in the engine; mutants as page-byte patches at asm labels, fixed N by n_force; a process pool.

- [kb lesson.mul-replaces-shift-add-exactly: C541 / D030 by Z80N MUL] demonstrated: exhaustive over the reachable inputs (4,227,201 + 65,536 cases), every register but R equal; the 8 x 8 path 216 -> ~46 T.
- [kb lesson.dma-copy-then-original-last-row: view copy by zxnDMA] demonstrated: DMA all rows, then the original's last row from DE07 with its pointers set: registers, 128K and self-modified bytes = the original.
- [card patch.substep-updates §Failure lookup] demonstrated: a held gear key shifted N times an update; found by a synthetic held key (none recorded).
- [card patch.substep-updates §Failure lookup] demonstrated: heading in byte steps: the render's matrix blended by the fraction, the game's put back; logic state checked apart from the view (VIEW_ONLY, COPY_REGS).
- [kb lesson.blitter-tiny-copies-cpu] observed: the 32-byte PUSH clear rows and <= 32-byte sky LDIRs gave no DMA gain in the model (18.5k vs 19k T); not done.
- [doc docs/NXC_PATCHES.md §4. Cheats] observed: POKEs at 0xE901 / 0xE97B / 0xF5DD are in bank 0 (in play), the snapshot saved with bank 3 at C000: the .pok names bank 0. Sharpened.
- [doc docs/NXC_PATCHES.md §3. The loading screen at ENTER] observed: no SCREEN$ block, a .z80 target: the user's screen staged as a record input (as Chase H.Q.). Added.
- [doc docs/NXC_PATCHES.md §1. Build options as menu toggles] demonstrated: the smooth build (other sites, hook page) as a toggle over steps: same banks and length; nxc read it back exactly. Added.
- [kb lesson.archive-poke-name-wrong-read-bytes: an archive POKE's name can be wrong] demonstrated: "easy steering" 62869-72 (bank 0, not ROM) only blanks the steering-wheel marker. Read what it writes first.
- [kb lesson.restoring-divide-short-path: D77D, dividend < divisor] demonstrated: the low 8 iterations only; 161,554 recorded projections equal.
- [kb lesson.skoolkit-sp2-register-slot: random registers by index] demonstrated: ADD HL,SP read slot 13 (SP2); keep it 0.
- [kb lesson.simpool-copy-results] demonstrated: the projection test's input recorder shared the case's pooled simulator and reset it; inputs first.
- [local: a hook leaves the stack below SP as the original (verify_steps compares it); h_cull cannot PUSH: SP walks the table]
- [local: trainer-on verification = the trainers' bytes in both sides of the differential verifiers + nxc.apply(chosen) vs the engine's build; an RZX replay with a trainer on would desync]

## Friction
- reuse: [local: verify_steps' capture (state + port reads at each update entry) and warm start are this engine's; the general pattern is card patch.substep-updates]
- retries: [card patch.substep-updates §Failure lookup] the steering-clamp control missed until the clamp acted on the last sub-step
- environment: [local: phase 1: editing the profile while auto ran invalidated the run (pool workers reload it); rerun]
- hand-rolled: [local: the prototype's two-pass ROMSIDE assembly became one source (ROM side under DISP)]
- environment: [local: Windows Python text writes CRLF: scripts write newline='\n'; the profile JSON has no final newline]
- scratch: [local: the phase 1 / phase 2 / ladder probes and measures (render profile, savings model, projection and clip tests, JNext pace logs) stay outside the repo: one-off]

## Route 2: finer time steps (proposed 2026-11-23, after hardware test 1)
Hardware test 1: the smooth build plays "just as unplayable as the original": the game still reads the controls and
moves the car once an update (~4 a second). Route 2a (user: "a good idea"): every update at 28 MHz as N sub-steps of
1 / N game time, paced to real time (user: 1 clock second = 1 s). Route 2b (own Layer 2 renderer) would build on it.
### Probes, build 2a, move-in
- The car is explicit per-update Euler inside 0xA423: position 0xA834 += velocity, angles 0xA856 += rates (fraction
  0xA9A5), gravity +12 airborne, speed 0x965B (0xF568), steering 0x96AC; the lap clock 0xA38A counts updates (0x950B to
  5). N = 1 replay = the recording byte for byte; with the accumulations scaled N = 2 / 4 match within rounding.
  Once an update: traffic (0xF92D, 4 phases), clock, timers, odometer, replay records; a time-out update runs plain.
- Rules (Spec in the engine): an 8-bit fraction a variable + a shadow, relaxation C by N, speed / N
  only after a velocity rebuild, steering +-30 / N, throttle words, 12 one-byte gates; the driver at 0x9E2F / 0xFC4C
  runs N x (PUSH CONT; JP 0x9E34). Render guards for new camera positions (latent in the original): clip vertex past
  0x9E11 (0xCEB9), span fill behind the camera (0xC7C0), shift-stub scale 0 / >= 7 (0xA0E7 / 0xD758). Push-out 0xA4DB whole.
- Pace: 3,110 lines an update, sub-step i's view no earlier than base + (i + 1) x 3110 / N, in lines 128-262, debt
  capped at 3 frames; N adaptive from the last update's busy lines a sub-step (section "N ladder").
  JNext 154 s: 120 clock s in 120.12 s. A 7FFD write resets MMU slots 0-1 to ROM: site 0x9E88 maps the page again.
- verify_steps: the RZX played once; at each update entry the 128K state and port reads; each update run by the build
  (NextSteps: route 1's model + line clock) and by Spec from the same warm state, compared (all 128K, registers but R,
  hook state, NR 7, slot 1); adaptive + fixed N = 1 / 2 / 4 / 5 / 10; N = 1 also against the recording. unit_tests_steps: runs
  of 20, synthetic states, guard edges, negatives as page-byte patches at labels. 6,220 cases, 0 mismatches, 207 s.

### Phase 1 (2026-11-24)
- Exact speedups (hooks at sites, the original's bytes checked): C541 (object multiply, 156 calls an update) ->
  h_mul8: 2 x MUL D,E, then the original's own last ADD HL,HL / ADC A,A (~205 vs 235 T); D030 (clip 8 x 8 path, 73
  calls) -> h_mul88 (~46 vs 216 T); unit tests exhaustive over the reachable inputs. View copy DC37 -> h_copy: a
  1,031-byte zxnDMA program (OTIR), then the original's last row from DE07 (HL 8FE0, H'L' 4FEF, DE49 = 1, DE4F = SP,
  DC41 at SP - 2) so registers and self-modified bytes are the original's; NextSteps models port 0x6B (5 T a byte).
- Lap time (1.1): 0xF503 adds a tick to 0x954B-0x954D once an update, 5 a second, like the race clock. 1.0 ran it once a
  sub-step, 4 to 5 times too fast (JNext: 1:39 of lap time in 24 s of race clock). Gate 0xF503 LD A,(nn) -> RET on all but
  the last sub-step. Spec had the same gap, so build = Spec saw nothing: the check now also holds eleven once-an-update
  counters (ONCE) against the recording's next entry, whatever N. An event (race start, checkpoint) may land one update
  early: the car reaches it inside the update; then every byte must be the one the original has after its next update.
- Race clock (1.1): the start countdown 0x91DC ends when the car moves (0xFD6D), and the clock (0xA3CF) counts no second
  before. The car moves in an early sub-step, the clock counts in the last: a start in the clock's fifth update lost a
  second. Gate 0xFD6D JR Z -> JR on all but the last sub-step; the same check found it (updates 559, 1069).
- Gears: a held gear key shifted once a sub-step (N = 4: 1 -> 3 in one update; down: 3 -> 0); gate 0xA658 RET Z ->
  RET on all but the first sub-step (asm g_gear, Spec STEP_GATES): 1, 2, 3, 3 as the original.
- Heading blend (display only, bl_on, default on): h_blend at 9EE3: d = A9A5 - 80h, M2 = D1A5 at heading +- 1,
  A96B-A973 := M + sign x ((|M2 - M| x |d| + 80h) >> 8); h_rpost puts the game's matrix back (Spec.h_blend = build).
  Logic: blend vs none, all 128K but VIEW_ONLY + registers but COPY_REGS equal (90 runs, 3,676 blends).
- Cost (model, c_sub mean / median / p95, f28 1.0): 516 / 495 / 803 -> 496 / 476 / 779. Look (JNext): objects a pixel or two apart from the unblended view; the mountain backdrop still steps.

### Phase 2 (2026-11-24)
- Exact hooks (unit tests vs the original routine: registers but R, 128K): D6E3 projection
  -> h_proj (kv / zv in the page, set by kvset and h_shift; divide D77D's low 8 iterations when HL < DE, EX AF,AF' as
  D7CB; stack residue rebuilt per path): 161,554 recorded + 40k random + 1,152 edges, 0 bad. 9F0D cull scan -> h_cull
  (IY walk, A94E per entry, stage 2 verbatim): 3,000 synthetic tables. CEF2 clip multiply -> h_cef2 (8 x 8 / 8 x 16 /
  16 x 16 on MUL; |b| = 8000h on 16 x 16 runs the original, whose loop drops bit 15): 40,289 pairs. 9 negatives.
- Model (1,552 updates, f28 1.0, lines a sub-step mean / p50 / p95): 496 / 476 / 779 -> P 443 / 430 / 680 ->
  E1 438 / 426 / 675 -> CEF2 437 / 425 / 674: 107k T an update (P 96k, E1 9k, CEF2 2k).
- Skipped: D086 (signed divide, A:A':HL / IXl sign; ~3k T); rotate (a hook a call: JP + JP 20 T vs CALL / RET 27 T;
  a gain needs D548 / D5AB / D28A + the D5FE loop (self-modified D6B7) in the page: <= 10k T); span fill / E2.

## Core 3.03 (2026-11-24)
- No read wait at 28 MHz (TECHNIQUES 1.0, nxsuite C01). "6.6-7.0" and K_INIT 6.6 = TECHNIQUES' 3.02.00 copy loops.
- Route 1: samples kept for K 4.0-9.99, K_INIT only the first window; model K 6.2 / 8.0 / 8.6: views 1,145 / 1,475 / 1,586.
- Route 2a model f28 1.0: c_sub p50 / p95 / max 477 / 779 / 919 (1.2: 570 / 932 / 1,101). Board K: page 36 offset
  1917 = K x 256 (smooth).

## N ladder (2026-11-24)
- N in 1 / 2 / 4 / 5 / 10. Sub-step i adds rate x w_i, w_i = floor(256 (i + 1) / N) - floor(256 i / N)
  N = 5 51 51 51 51 52, N = 10 25 26 25 26 26 25 26 25 26 26; the shares sum to 256, so a constant
  rate moves exactly the whole step; N = 1 / 2 / 4 = the old shifts (mkinc: 2 x MUL). Relaxation C 33 / 17 at N = 5 /
  10 ((1 - C / 256)^N 0.5016 / 0.5030; N = 2 / 4 0.4999 / 0.4975). Throttle step
  500 / N.
- Rule: the first rung 10 / 5 / 4 / 2 with c_sub <= its stay threshold if at or below the current
  N, else <= its up threshold; none: 1. c_sub = cost / N (div8). C10 286 / 261, C5 572 / 522 (92 / 84 % of UPD_L / N:
  every target at the same beam line, the band wait a constant lag), C4 660 / 600, C2 1350 / 1200 (unchanged).
- Model (f28 1.0, 1,552 updates; c_sub at forced N = 1 / 5 / 10 agree): N 10 / 5 / 4 / 2 = 3 / 64 / 16 / 18 % (old 4 / 2:
  82 / 18 %); f28 1.2: 1 / 45 / 16 / 39 %.
- JNext (3.02-like ratio, 10,000 frames): 860 updates, N 301 / 209 / 163 / 187; views 2.000 / 1.000 frames apart at
  N = 5 / 10; 0 early; 120 clock s in 120.26 s (phase 1 120.12). 17 updates over 10.3 frames, worst 29.4: a cheap scene
  (c ~150) picks 10, the next costs 600-770 a sub-step (model RZX: 4 over 11 frames, worst 15.8; old ladder none).
  History rules do not fix it; a remedy: merge the remaining sub-steps mid-update (a Spec change).
- Owner 2026-11-24: rung 10 off (JNext 17 / 860 updates over 10.3 frames, worst 29.4, after cheap N = 10 picks)
  until a cheaper renderer: asm N10_ON = 0 (lad_tab's rung-10 thresholds x 0), engine N10_ON (LADDER = LADDER_ALL
  without 10); Spec / verify keep fixed N = 10; negative "N rule picks 10 while disabled". Phase 2 build: model N 5 /
  4 / 2 = 1,265 / 165 / 122, 12 over 10.3 frames (worst 11.3); JNext 579 / 186 / 98, 6 / 863 (worst 11.7), 120 clock s
  in 120.13 s. Rung 10 back (scratch): model 19 (14.3), JNext 13 / 861 (23.3).

## Further work (investigated 2026-11-24)
- Easy steering: POKE 62869-72 (0xF595, bank 0) only blanks the steering-wheel marker: misnamed. Real steering: 96AC,
  A6D2 / A6DC +-30 (sub-stepped), clamp +-120; turn rate A7F6-A81E. Candidate "half turn rate" A7FA / A804 1E -> 0F.
- Render profile (mean 878k T an update, p95 1,362k): divide D77D 19 % | span fill C5C3-C86B 15 % | projection glue 9 %
  | vertex rotate 8 % | view copy 7 % (DMA'd since) | object glue 7 % | clip 7 % | object mul 6 % | cull scan 9F0D 6 %.
  Phase 2 did the projection + divide fast path, the cull loop and CEF2 (107k T). Left: E2 cull bucket index ~40k
  (M); G span fill (PUSH / DMA on long spans) ~20-40k (M-L). Measured not to pay: D shift stub (54 T a call), F clear / sky. A double buffer is impossible
  without changing the render (back buffer linear in bank 2 slot 4 with code at 0x9000; the ULA reads banks 5 / 7 only).
- Pace: 10 frames an update IS real time; faster = turbo (not planned unless the owner asks).
- Route 2b (own Layer 2 renderer, MUL, DMA fills): 3-5 KB + a data converter, the 23 logic-read addresses; L.
- Input is read every sub-step (CALL FE22 at 9E71; key -> view ~1.5 x slot: N = 4 3.75 frames, original ~19). Heading is a byte (1.4 deg): blend done in phase 1; the mountains still step.

## Loading screen, trainers, .nxc (2026-11-23)
- Screen: none on the tape; the user's HardDrivin.scr (6,912 bytes, MD5 92c6cbc7) staged as hard_drivin_loading.scr
  (record input, local only); _loading builds: header byte 10 = 2, the screen after the header (as chase_hq).
- .nxc (auto): main = steps + screen; toggle "Original time steps" (logic) = smooth + screen (the same banks and
  length, 3 sites against 20); plain stays outside (fix off = the original). 5 cheats from hard_drivin_verified.pok.

## Trainers
Off by default; TRAINERS in the engine; trainer_pok writes the .pok after checking each original byte (bank field 0
at 0xC000 up: the code page in play is bank 0, the snapshot is saved with bank 3 paged). Sources: Tipshop /
Multiface POKEs (Gerard Sweeney, Hippy Smith), checked against this snapshot by the main session.

| Trainer | Bytes | Effect checked |
|---|---|---|
| Infinite time | 0xA3D8 01 -> 00 (SUB 1 at 0xA3D7) | BCD clock 950C / 950D unchanged (also the borrow from :00) |
| Hard pilot | 0xA5EE 02 -> FF (LD A,2 at 0xA5ED) | 965D = FF, original 2 (the car floats after the first crash) |
| 9 replays | 0xF5DD 02 -> 09 (LD A,2 at 0xF5DC) | 950E = 9, original 2 |
| Infinite off-road | 0xA356 A7 -> AF (AND A before JR NZ) | always the on-road path 0xA359; original 0xA35F when 951E > 0 |
| No crashes | 0xA8D1, 0xE901, 0xE97B 35 -> 00 (DEC (HL) on 958B) | 958B not decremented |

Left out: "easy steering" 62869-62872: display only (steering-wheel marker), see "Further work".
Checks: trainer_conflicts() empty; unit_trainers 5 / 5 negatives; each on: both builds boot, nxc.apply(chosen) = the
engine's build (12 / 12); all five on, whole RZX: smooth 3,112 checks, steps 6,220 cases, 0 fail. Recorded arrivals: 0xA356 1,501, 0xA3D7 309, 0xA5ED 90; 9 replays and No crashes: synthetic states only.

## Hardware checklist
Test 5 (1.1: steps eda76a4b, _loading b5cb9d1e; the lap time beside the race clock; the ladder alone as a second pair): not yet
run. Feel vs test 3, hitches
when the view fills after a near-empty scene, stopwatch, gears, events, soak.
Test 3 (phase 1: steps 9cc6f829, _loading 9d1a130d, _noblend 51f63a0f): done 2026-11-24 on
core 3.03, owner: "new builds work great on hardware". Items not reported one by one (stopwatch, soak, gears). Blend vs
noblend: not distinguishable (expected: a pixel or two on slow on-road turns); blend stays default.
Test 4 (the .nxc, not yet run): ENTER shows the loading screen, the game starts on the steps build; toggle "Original
time steps" gives the smooth build; each trainer on its own (clock stops, off-road ignored, no crash count, 9
replays, Hard pilot float after a crash) and all together.
Test 1 (route 1: smooth 9fb23f8e, plain d74f75e6): "just as unplayable as the original" (user).
Test 2 (route 2a: steps 46e06774 = the prototype): "the steps one plays much better!"; stopwatch not reported.
