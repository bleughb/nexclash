# the_sentinel (48K, 3D filled-polygon landscape strategy, Crammond)

Techniques: none (no card applied as a recipe; the game's own engine, the pan step held as patch.pace-limiter says, R kept as patch.preserve-r says)

## Next session
Stage: B2 passed (bulk, smoothness route), engine the_sentinel. Inputs: the_sentinel.szx (md5 c9ce5584; `auto` writes it as a .z80 first), the_sentinel.rzx (md5 3579bad2, 4400283 frames). Next: a board test of the default build (views appear sooner, turning and enemies at the original's speed), then the optional full replay (B3).

## Snapshot and start (0b)
48K, PC 0x0038 (ROM IM 1 handler), IM 1, SP 0xE30D, border 0; BASIC loader (CLEAR 26000, LOAD "Sentinel1"CODE 52480, USR 52480); plain-.nex boot: OK at A1 (tail at 0x5B00, simulated boot reaches the snapshot PC; only the 78 tail bytes differ, and every byte of 0x5B00-0x5BFF is written by the game before it is read: write-first, first write at 0xC181). The A0 failure "48K block is too short (24358 bytes)" was the converter reading the SZX as a version 1 .z80: the SZX start state is written as a .z80 first (SkoolKit, RAM and registers compared equal), then `convert --tail 0x5B00` (the converter finds no automatic place: SP 0xE30D is in the top 16K). SZX snapshot has an unsupported MFCE block (warning only).

## Suitability and coverage (stage 0)
- Moving figures: unclear. The view is a redrawn 3D landscape (63% of frames repainted); the figures (sentinel, sentries, robot, trees, boulders) are drawn inside it as scenery polygons.
- GATE: OK - every CALL site to the top plot routines in code that ran was reached. Person-played recording; no open calls (survey/open_calls.json sites empty).
- Decision: suitable (A1: no figures to convert; the improvement is the smoothness route, owner addendum 2026-12-20)

## Observations (basis; scope: this recording)
- observed: 0xB3C6 copies a back buffer (0xC640-0xE4FF) to the screen by block copy (91% of pixel bytes); composers 0xB599, 0x98FD (8016 calls, fills), 0x9874; 0xBC09 and 0xB9F3 draw from the main loop.
- observed: IM 2 (vector 0xFEFF) with 13922 interrupts in 15001 frames; clash SLIGHT 0.2%.
- inferred: figures are not separate sprites but polygon fills into the back buffer, so a sprite conversion needs the object list, not a plotter hook.
- observed (A1, code): 0x98FD (span fill) draws into the screen when (0x6555) = 0 and into the pan buffer 0xC640-0xE4FF when (0x6555) = 25 (0xB23F before the strip render 0xA26A); its end-of-area test 0x99EB CP 88 is set to 0x58 or 0xDD at 0x9907. So a full view is drawn straight onto the visible screen, back to front, by the painter loop 0xA223 (rows 0x6537..0x6538 via 0xA33B), and a pan strip is drawn into the buffer first.
- observed (A1, code): a turn is a pan: the loop 0xB2F5-0xB322 waits for the ISR flag 0xC151 (set every interrupt while 0x60C1 > 0, 0xBE1B), then 0xB3C6 moves the view one column (0xB4B1 left with LDI, 0xB43F right with LDD, 0xB523 / 0xB555 up / down through 0xB599) and 0xB3FF copies the new column from the buffer; 0x60C1 counts the steps left.
- observed (A1, code): the game clock is 0x83B1: it ticks the enemy timers 0x6020-0x6037 (DEC at 0x83CD, 205/256 of the calls through the carry at 0x83B4). The ISR 0xBD7E calls it every interrupt (0xBE3F) except during a pan, when the pan loop calls it once per step (0xB31B). The main loop 0x8311 handles one enemy per pass (0x8D9B, slot 0x6500) and acts only when its timer is below 2 (0x8DDB). Keys are read in the ISR (0xBDAF, 0xBDD4, 0xC305).
- observed (A1, recording, first 60,000 frames, probe_a1/tsplit.py, T split by the innermost known routine): painter 0xA33B and its fills 28.8 % of all T, the timed dissolve 0xB9F3 17.6 %, pan steps 0xB3C6 10.1 % (3,752 steps, median 108,987 T = about 1.5 frames each), ISR 5.4 %, the rest 37.3 % (mostly the beeper tune 0xE6FA-0xE7xx with delay loops, the projection code 0x9000-0x9Cxx and the random number routine 0xAD1F).
- observed (A1, code): timed code that must keep 3.5 MHz: 0xB9F3 (OUT (254) with DJNZ delays 0xBA4B-0xBA5A, random dissolve reading R at 0xBA98) and the tune 0xE700 (OUT (254) with DEC A delay loops). R is read at 0x8A80, 0xBA98, 0xBC90, 0xBC93.
- observed (A1, whole recording, 4,400,283 frames, tools/probes/rzx_census.py): every routine of the design runs to the end (last hits after frame 4,393,000): pan steps 0xB3C6 330,076 = 0xB4B1 112,392 + 0xB43F 120,540 + 0xB523 47,216 + 0xB555 49,928 (no other pan mode); new columns 0xB3FF 232,932; painter 0xA33B 4,188,520, fills 0x98FD 2,160,467 and 0x9874 47,792; game clock 0x83B1 3,516,144; dissolve 0xB9F3 8,060; row copy 0xBC09 8,927.
- unknown: whether a faster full view changes how often enemies act within a real second (the timers are interrupt-driven; the one-enemy-per-pass loop only adds latency): measured at B2 (enemy actions per 1000 frames, original against the build).

## Patch plan (STANDARD 4-5)
- Routine 0xB3C6: screen copier. Evidence: 0xB4DB LDI
- Routine 0xB3FF: screen copier. Evidence: 0xB41E LD (HL),A
- Routine 0xB599: screen copier. Evidence: 0xB5B8 LDI
- Routine 0x98FD: back buffer writer. Evidence: 0x9A29 LD (HL),A
- Routine 0x9874: rectangle filler. Evidence: 0x98BE LD (HL),E
- Routine 0xBC09: screen copier. Evidence: 0xBC2E LDIR
- Routine 0xB9F3: other. Evidence: 0xBA93 LD (HL),A
- Routine 0x83B1: other. Evidence: 0x83CD DEC (HL)
- Roles read from the code (A1): 0xB3C6 is one pan step (column shift of the view by LDI / LDD, up / down by 0xB599), 0xB3FF the new column from the pan buffer, 0x98FD the polygon span fill (screen or pan buffer by (0x6555)), 0x9874 a filled block (sky / ground rows), 0xBC09 a row copy by LDIR, 0xB9F3 the timed random dissolve with beeper sound, 0x83B1 the game clock (enemy timers).
- Route: smoother view (owner addendum 2026-12-20, Castle Master / Hard Drivin' route). Game updates keep the original pace: the clock 0x83B1 stays interrupt-driven, keys stay in the ISR. The renderer runs at 28 MHz: the painter 0xA223 / 0xA33B with its fills 0x98FD and 0x9874 and the projection it calls, for full views (onto the screen) and pan strips (into the buffer). A full view that is drawn line by line for seconds at 3.5 MHz appears about seven times sooner, drawn the same way, back to front.
- Pan steps: each step (0xB2F5-0xB322) runs its copy at 28 MHz (no tearing: about 14,000 T at 3.5 MHz-equivalent instead of 108,987, inside one frame) and is held to its original duration, because the pan loop ticks the game clock once per step (0xB31B): a faster pan would run the enemy timers faster. The held time shows one in-between view per step (the view shifted by half a column from the buffer) where it fits; candidate, kept only if B2's look and pace pass.
- Paint: `NO_SPRITES` with `scenery_map` = the ULA colour cells (no figure is a sprite; the view is polygon fills, no tile map).
- Kept at 3.5 MHz and unhooked: the ISR 0xBD7E, the dissolve 0xB9F3, the tune 0xE700, every OUT (254) sound.
- Option (NXC, off by default): "Fast turns" (pan steps not held: the pan and its game clock as fast as the step copy). Option (NXC, off by default): "Show each view when complete" (the full view drawn into a hidden screen and shown at once; default keeps the original's visible drawing).
- Chosen: patch.pace-limiter (hook.faster_than_original true: a pan step is 108,987 T median at 3.5 MHz and 0xB31B CALL 0x83B1 ticks the game clock once per step; the step waits for its original time), patch.preserve-r (exec.game_reads_r true: 0xBA98 LD A,R, also 0x8A80, 0xBC90, 0xBC93). Rejected: patch.inbetween-views for full views (the view is still between actions; no camera moves to interpolate), patch.ink-rectangle-sprites and patch.xor-overlay-keep-ula (no figures: everything is polygon fills), patch.scratch-redirect (mem.hook_page_slot_free false), patch.display-atomic-switch (a sprite image switch; the hidden-screen view is an option without it).
- Defaults 1-5 (figures as sprites): none applied: this route converts no figure; everything stays on the ULA in the original's colours.
- Default 1: not covered: the smoothness route (owner addendum 2026-12-20) converts no figure: the landscape, the Sentinel, sentries and trees are polygon fills on the ULA, drawn faster, not sprites.
- Default 2: met: scenery, HUD, score and text stay on the ULA: the hooks only change the CPU speed around 0x9DA8 / 0xB3C9 and wrap 0xBD7E; the verify compares RAM (the screen included) after every view, pan step and interrupt (Verify (B2)).
- Default 3: not covered: no sprite is drawn, so there is no sprite depth; the original's painter order (back to front) is unchanged.
- Default 4: not covered: no figure is converted; every colour cell stays the original's (visible colour cells: 0 differ after every view).
- Default 5: not covered: no sprite is ever shown, so none needs turning off on menus, pause or messages.
- Blitter evaluation: CPU: the only block moves are the pan step's LDI / LDD column shift (30 bytes x 184 rows, about 5,500 bytes a step in rows of 30) at 0.004 to 0.008 steps a frame (about 45 bytes a frame on average, 5,500 in the worst frame), and each step is held to the original's time anyway, so a faster copy gains nothing; rows of 30 bytes are per-row jobs, below the crossover (lesson.blitter-tiny-copies-cpu, lesson.blitter-hardware-benchmark: per-row jobs lose). Views are polygon span fills by LD (HL),A, not block operations. Candidate kept for the "Show each view when complete" option only (one 6,144-byte copy a view by zxnDMA, CPU fallback): not built, owed with that option.
- Pace start: 384-391:2; 816:ENTER; 883:ENTER; 1493-1499:0; 1808-1809:8; 1817:8; 1825:8; 1833:8; 1849-1851:8; 1855:8; 1868-1873:0; 1874:0+7; 1875-1879:7; 1880-1903:7+8; 1934:B
- Pace keys: 8
- Pace pass: 0x83B1
- Design asks: effects
- Plain .nex: `convert` on the .z80 of the SZX start state with `--tail 0x5B00` (see Snapshot and start).
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Owner words for the route (addendum of 2026-12-20, PROGRESS.md: sir_fred / avalon / ant_attack / the_sentinel to bulk with it, "Yes, all four"): "a goal is also to improve game smoothness. Refer hard drivin, castle master as two examples"; "to be clear, ANY game should be able to be improved, regarding ''faster computer turns'' - incorporate those types of speedups into an option in the NXC".
- Speed revisit: 2026-12-21, pace 0.97 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look owed: 2026-12-22, B2 passed on the agent-judged look (4 moments, pace 1.09 (simulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it
- Divergence advisory: 2026-12-22 11 unknown of 1382 divergence(s); first: divergence at pass 1, frame 1935 not proven timing or fault: registers SP differ at the return of hook 0x9DA5 (at 0x93D2): build SP=FFCC, original SP=FFCE (after an interrupt was taken inside a hook call (hook 0x9DA5): the original gets it as many T after the site, at most at the return); evidence {
- Look: agent-judged 2026-12-22, checklist a-h passed (a, b, f, g, h); c, d, e not applicable (a route with no sprites); g not judged: at moments with no sprite the pictures show other scenery (cells that agree: frame 2235 (build frame 2380) 50 %, frame 2535 (build frame 2537) 63 %, frame 2835 (build frame 2829) 64 %, frame 3135 (build frame 3123) 100 %): out of step, or the build changed it: compare the pictures; 4 moments, pace 1.09 (simulator); defer-to-owner (the owner may overturn it)

## Build (B1)
- Hooks (asm/the_sentinel_hooks.asm, 880 bytes): code and state in RAM page 24 at slot 1 (a copy of the 48K ROM's 0x2000-0x3FFF with the hooks in its 0xFF span from 0x386E and the state at 0x3CC0-0x3CFF; the tail maps it after the alt ROM, `ram_slot1_after_alt`); alt ROM image 1 = Sinclair's ROM whole (slot 0); tail at 0x5B00 (written first by the game), printer buffer put back after NEXLOAD.
- e_view (local.view.entry 0x9DA5: LD HL,0x656E -> JP e_view): the renderer from 0x9DA8 at 28 MHz, the caller's speed back at its return; no hold (a view about 8 times sooner in the simulator, drawn the same way).
- e_step (local.pan.step.call 0xB30B: CALL 0xB3C6 -> CALL e_step): the click 0x8D03 at the caller's speed, the body 0xB3C9 at 28 MHz inside a pace window (hlib_pace) held to the original body's time by mode: left 106,836 T, right 107,322, up 95,527, down 95,541, up / down at 7 steps left (new rows through 0xB599) 186,777 / 224,194 (probe_b1/steps.py over 30,000 frames: each mode's steps within 10 T but these two). The last step (0x60C1 negative: the original's RET M) is not held. Option byte v_fast: NXC option "Fast turns" (off; logic true).
- isr_w (local.irq.install 0xC206: the operand 0xBD7E -> isr_w, the JP at 0xFFF4): its own work at 28 MHz, the game's routine 0xBD7E at the game's speed (the speed a 28 MHz hook latched, else the speed in force), its time held out of the pace window (hlib_pace_hold / resume), NextREG 7 selected again at its exit.
- R kept at every return to game code (patch.preserve-r): each hook reads R at its entry and after each game routine it calls and sets it before each call and its return.
- Disposition: no open calls (survey/open_calls.json empty); every site is in docs/sites/the_sentinel.json.
- Verify (B1, 3,000 frames): IDENTICAL: 12 views, 24 pan steps (24 held), 2,385 interrupts, 1 install; units 32 cases at the four speeds; the build's time on the Next model: views x 0.125 of the original, pan steps x 1.011, interrupts x 1.166 (2,102 T -> 2,450 T a call: the wrapper's entry and exit at 3.5 MHz). Negatives: R one M1 off (view), speed left at 28 MHz after a view, step not held, interrupt routine at 28 MHz inside a view.

## Verify (B2)
- auto (quick 2,000 frames): IDENTICAL: 6 views, 8 pan steps (8 held), 1,615 interrupts, 1 install; Fast turns 2,001 frames IDENTICAL (no step held); units: interrupt 24, step 12, view 12 cases at the four speeds; negative controls 4 of 4 caught; ROM paths pass (from the .z80); boots OK (plain, speed, Fast turns; with and without NEXLOAD; over a system ROM that differs in every byte).
- Visible colour cells: method: after every view the 768 screen colour cells of the build against the original after the same view (the memory compare of every byte either side wrote); 4,608 cells checked after 6 views; 0 hold a figure colour; the original had 0: the smoothness route converts no figure, the game draws in its own colours and no view writes a colour cell (0 written).
- Pace and blitter (per hook, the Next model, 3.5 MHz T): interrupt 0.807 a frame, original 1,425 T, build 1,753 T (x 1.230: the wrapper's own work at 28 MHz, the game's routine at its own speed), worst 7,309; pan step 0.004 a frame, original 111,715 T, build 112,930 T (x 1.011, held), worst 225,696; view 0.003 a frame, original 9,326,783 T, build 1,166,112 T (x 0.125), worst 2,977,604. Block moves: the pan step's column shift only (about 5,500 bytes a step in rows of 30); views fill spans by LD (HL),A. Dry run (simulator): 566 passes of the game clock 0x83B1 in the original, 564 in the build (0.996).
- Divergence check, looked into on 2026-12-22 (the stage's own window compared nothing: it ended before the first pass; from the first pass at frame 1935 over 2,600 frames: 2,541 passes, 2,471 timing, 11 unknown). Every unknown has a cause, none is a fault:
  - All 11 are passes of the game clock that fall inside a running view. The view hook calls the renderer, so its own return address is on the stack: SP is 2 lower than the original's until the view ends, by design, and the check cannot match that.
  - The same check at the main loop (0x8311, never inside a view) with interrupts replayed at the same game instruction: 29,891 passes over 1,500 frames, 873 timing and 19 to explain. 1: the interrupt jump's operand 0xFFF5 (the wrapper's address, by design). 14: the end state equal but for R, always by the same 23: an interrupt during a pan step's wait, whose own instruction fetches the hook does not add (the known limit of patch.preserve-r; R only feeds random numbers here). 4: an interrupt on the pass address itself, which the replay stops before.
- The build ahead of the original, measured frame by frame (every shown screen of both, frames 1800-4200, the look's keys): both run the same pans and end on the same picture (100 % of the view's cells from frame 2995 / 2697 on). The original stands still for 22 to 40 frames before each pan step while it draws the next strip; the build never does. The build's picture at frame 2537 is the original's of frame 2822 (100 %), at 2829 and 3123 its final one (100 %), at 2380 its frame 2630 (98.5 %, caught in mid-pan). So the 50 to 64 % scenery agreement of the look's moments is the build being further on, not a drawing fault.
- The energy icons (10 units in the original, 8 in the build at the look's moments), counted on 2026-12-23 in the simulator:
  - The 2 units are a boulder the player made (one write at 0x7ECC, frame 1937), not a sentry: the enemies' drain (0x9221, 1 unit each) ran 0 times on both sides. The look's keys are timed by frame. Its short taps of 8 (frames 1808-1855) turn the build's view by 16 steps and the original's by 0, because the original only turns if the key is still down when the new strip is drawn. So B at frame 1934 meets another view: a legal square in the build, refused in the original. (An earlier note here said the press was missed: wrong.)
  - The same keys following the picture (each turn key held until the turn starts, the next key 25 frames after the picture is finished): 16 steps, then B, on both sides: 10 -> 8 on both.
- Enemies against the player (from the first use of energy; the same script of turns, 25 frames of thought each; the enemies' clock is 0x83B1):
  - Standing still: an enemy turn every 753 ticks and a drain every 141 on both sides; first drain at frame 4,340 / 4,313 (original / build), the 27 being the shorter first redraw.
  - Turning all the time: an enemy turn every 750 ticks on both sides (816 to 847 frames / 850 to 863); first drain at frame 4,684 / 4,852, tick 4,354 / 4,306, after 61 / 100 of the player's turns; then a drain every 164 to 195 frames / 163, every 2 / 3 turns.
  - So the enemies do not get ahead: in real time they are at the original's speed within 4 %. But the player gets about 1.6 times as many looks for each enemy turn: the default build is easier in that way.
- What the player feels: each turning step lasts as in the original, but the wait before each strip is nearly gone. A held key turns 8 steps in 81 frames (original 104), and a tap of about 6 frames turns the view where the original needs about 28. "Turning at the original's speed" is true of the steps only.
- B2 of 2026-12-23 (current main): PASS, the same .nex files. Its strict-window pace of 1.09 is not a speed of the build: the re-sync copies the original's stack over the view hook's return address, so the build stays at 28 MHz in the check. The pace to use: 1.00 free run (simulator), 0.97 emulator (600 updates; 0.96 over a 140-update probe).
- Why the emulator's pace reads below 1.00: the clock 0x83B1 ticks once an interrupt, but once a pan step (about 2 frames) while turning. With views drawn sooner the build spends more of the same time turning, so fewer ticks fall in the window; the interrupt rate is equal (50.00) and the hooks cost under 1 %. Faster hooks would not change it.
- hookdiff (B1, advisory): PASS; the build diverges at the input writer 0xC0AD after a view (2 game RAM addresses): by design, the view ends sooner so the game reads its keys at a different frame; 0xFFF5-0xFFF6 is the interrupt jump's operand (the wrapper).
- JNext probe before the check (the notes' Pace start / keys / pass, keyboard only): play reached, 48.00 game updates a second against the original's 48.25; ratio 0.974 (worst third, the quiet one +2.70 %), penalty +0.48 % over 600 updates; worst 20-update window +30 % (one window).
- JNext probe again after the toolkit merge (200 updates, same keys): play reached, 48.00 updates a second against 50.00; penalty +3.00 % (ratio 0.971), quiet and busy thirds 0.00 % / +0.99 %, one 20-update window +27 % with 5.5 ms of hook time an update (a held pan run); the counted check keeps the measured 0.97.
- Look moment 1: the landscape on both sides, no figure to convert (smoothness route); the build is out of step (build frame 2380 against 2235): the faster views put it ahead, so it shows a later step of the same turn (the original shows it at frame 2630) where the original still shows the raised square; HUD bar the same; the energy icons differ (the build's magenta icon is the game's own colour; keys are read at other frames, hookdiff 0xC0AD); nothing left behind
- Look moment 2: the same landscape; the build a view ahead again (the ground filled in where the original shows the sky and the boundary lines); no figure, colours the game's own green on black, HUD the same, nothing left behind
- Look moment 3: the same ground view on both sides, the build looking slightly lower (one view further); the cursor shown alike; colours and HUD the same, nothing left behind
- Look moment 4: the same ground view on both sides, the cursor shown alike; colours and HUD the same apart from the energy icons (as moment 1), nothing left behind
- The recording is 4,400,283 frames (about 24 hours of play): the full replay (B3) is long; the record's minutes are an estimate.

## Lessons
- [kb lesson.game-clock-ticked-by-draw-loop: e_step] failed (B1): one hold target a pan mode was not enough: the up / down steps at 7 steps left compose new rows through 0xB599 (186,777 and 224,194 T against 95,5xx) and ran unheld-short (12,278 T); a target keyed by mode and by that step fixed it.
- [kb lesson.isr-hook-restore-interrupted-speed: isr_w] failed (B1): an interrupt wrapper whose own entry and exit ran at the caller's 3.5 MHz cost x 1.40 of the original routine a call; doing the wrapper's own work at 28 MHz and switching to the game's speed only around 0xBD7E brought it to x 1.17.
- [kb lesson.szx-snapshot-convert-to-z80] worked (A1, B1): an SZX snapshot must be written as a .z80 before `convert` and before the ROM path check: both read it as a version 1 .z80 and fail with "48K block is too short (N bytes)"; the engine converts it (SkoolKit Snapshot.get, write_snapshot) and points the ROM path check at the .z80.
- [kb lesson.game-clock-ticked-by-draw-loop: e_step] worked (B1): the pan step held per mode to the recorded body time keeps the step x 1.011 of the original with the body at 28 MHz; up / down steps that compose new rows are 2 to 2.3 times longer and need their own targets.
- [kb lesson.szx-snapshot-convert-to-z80] process: `convert` given the recording's SZX start state fails with "48K block is too short (24358 bytes)" (it reads the file as a version 1 .z80); written as a .z80 with SkoolKit (RAM and registers equal) it converts, here with `--tail 0x5B00` from a write-first scan.
- [kb lesson.look-align-moments-by-progress: evidence extended with The Sentinel] worked (B2, 2026-12-22): pictures that differ at the look's moments were settled by saving every frame's screen of both sides and finding the build's picture among the original's: equal at another frame is further on, not a fault.
- [kb lesson.game-clock-ticked-by-draw-loop: evidence extended] failed (B2, 2026-12-23): the notes explained a different energy count without counting it, and were wrong; writes by address (player 0x7ECC, enemy 0x9221) and keys that follow the picture settled it.
- [kb lesson.divergence-classes-timing-or-hook-fault: evidence extended with The Sentinel] process (B2, 2026-12-22): a hook that calls game code keeps its return address on the stack, so a pass inside that code never matches (SP 2 lower) and reads as unknown: take a pass address outside every hooked routine.
- [kb lesson.game-clock-ticked-by-draw-loop: pan loop 0xB31B] process: a game clock that a drawing loop ticks once per step (here the pan) runs faster when that loop runs at 28 MHz; hold those steps to their original time while the other renders run free.

## Friction
- reuse: [local: probe_a1/tsplit.py, a T split by innermost known routine with the ISR apart, written for this game's renderer list; a shared form would take the routine list as arguments]
- retries: [none: no attempt lost to a toolkit mistake]
- environment: [local: `convert --rzx` analyses the whole recording (4,400,283 frames, hours) with no --stop; stopped and replaced by a 30,000-frame write-first scan and `--tail`]
- hand-rolled: [kb lesson.szx-snapshot-convert-to-z80] the SZX to .z80 step done by hand with SkoolKit (the documented method; no toolkit command does it)
- scratch: [local: probe_a1/szx2z80.py and tsplit.py kept in the run folder only]

## Technique use
- patch.pace-limiter: used: the pan step hold (game clock ticked per step)
- patch.preserve-r: used: R read by the dissolve and the random routines
- tools/probes/rzx_census.py: used: whole-recording counts of the renderer routines (run folder census_whole.txt)

## Lesson use
- lesson.delay-loop-screens-at-28mhz: helped: the dissolve 0xB9F3 and the tune 0xE700 are delay-timed and stay at 3.5 MHz
- lesson.survey-rows-main-loop: helped: the survey's 0xB9F3 row (T max over 20 frames) is the timed dissolve, not a plotter
- lesson.figure-colour-cells-read-back-as-map: no help: no figures; the fill reads the screen only to merge its own spans (0x9A7F)

## Stage log
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-21 A1 (bulk, standing answers + smoothness addendum): checkout moved to current main; renderer, pan and game clock read from the code; smoother-view design; plain .nex built (SZX written as .z80, tail 0x5B00).
- 2026-12-22 B1 (bulk): sites table, hooks in RAM page 24 at slot 1, engine with verify, units and negatives; plain, speed and Fast turns .nex boot OK.
- 2026-12-22 B2 (bulk): visible colour report, pace and blitter lines, record.
- 2026-12-22 B2 again on current main: the paint names, the divergences and the look's differences explained; the .nex files unchanged.
