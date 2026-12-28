# the_sentinel (48K, 3D filled-polygon landscape strategy, Crammond)

Techniques: none (no card applied as a recipe; the game's own engine: the time a view saves given back and the pan step held as patch.pace-limiter says, R kept as patch.preserve-r says)

## Next session
Stage: B2 passed, beta 1.0. Smoothness route, engine the_sentinel (the original's pace is the default). Inputs: the_sentinel.szx (md5 c9ce5584; `auto` writes it as a .z80 first), the_sentinel.rzx (md5 3579bad2, 4400283 frames). Verified by a sample of the recording: its first 20,000 frames and 24 sections at random places, 68,000 frames (1.5 %), not the whole. Next: a test on a board; the whole recording only if a fault shows.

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
- Goes for each enemy turn (a turn, a look up or down, a new view): measured at B2, see "The player's pace".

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
- Route: smoother view (owner addendum 2026-12-20, Castle Master / Hard Drivin' route). The clock 0x83B1 stays interrupt-driven, keys stay in the ISR. The renderer runs at 28 MHz (the painter 0xA223 / 0xA33B with its fills and the projection), for full views (onto the screen, hidden under one colour by the game) and pan strips (into the buffer). The picture is there about eight times sooner; the time saved is waited out at the main loop's start 0x8309, before the next command is taken, with the clock running as in the original's drawing.
- Pan steps: each step (0xB2F5-0xB322) runs its copy at 28 MHz and is held to its original duration, because the pan loop ticks the game clock once per step (0xB31B). The copy starts when the beam is below the view: no frame shows a step half made (the original tears nearly every step).
- Paint: docs/ENGINE_CONTRACT.md "REQUIRED, painting" asks of an engine with `NO_SPRITES = True` the `scenery_map` only: no figure is a sprite, so there is no figure colour or pattern to replace. `scenery_map` = the ULA colour cells (the view is polygon fills, no tile map), kept for a later Layer 2 paint.
- Kept at 3.5 MHz and unhooked: the ISR 0xBD7E, the dissolve 0xB9F3, the tune 0xE700, every OUT (254) sound.
- Options (NXC, off by default; owner rule 2026-12-20: speedups that change play are options): "Quick turning" (no wait after a turn or a new view: about 1.6 to 1.9 times the looks for each enemy turn) and "Fast slide" (pan steps not held; the enemies' clock runs faster with them, the looks for each enemy turn stay). Any mix works: one byte each.
- Chosen: patch.pace-limiter (hook.faster_than_original true: a pan step is 108,987 T median at 3.5 MHz and 0xB31B CALL 0x83B1 ticks the game clock once per step; the step waits for its original time), patch.preserve-r (exec.game_reads_r true: 0xBA98 LD A,R, also 0x8A80, 0xBC90, 0xBC93). Rejected: patch.inbetween-views for full views (the view is still between actions; no camera moves to interpolate), patch.ink-rectangle-sprites and patch.xor-overlay-keep-ula (no figures: everything is polygon fills), patch.scratch-redirect (mem.hook_page_slot_free false), patch.display-atomic-switch (a sprite image switch; the hidden-screen view is an option without it).
- Defaults 1-5 (figures as sprites): none applied: this route converts no figure; everything stays on the ULA in the original's colours.
- Default 1: not covered: the smoothness route (owner addendum 2026-12-20) converts no figure: the landscape, the Sentinel, sentries and trees are polygon fills on the ULA, drawn faster, not sprites.
- Default 2: met: scenery, HUD, score and text stay on the ULA: the hooks change only the CPU speed and when the game goes on; the verify compares RAM (the screen included) after every view, wait, colour fill, pan step and interrupt (Verify (B2)).
- Default 3: not covered: no sprite is drawn, so there is no sprite depth; the original's painter order (back to front) is unchanged.
- Default 4: not covered: no figure is converted; every colour cell stays the original's (visible colour cells: 0 differ after every view).
- Default 5: not covered: no sprite is ever shown, so none needs turning off on menus, pause or messages.
- Blitter evaluation: CPU: the only block moves are the pan step's LDI / LDD column shift (30 bytes x 184 rows, about 5,500 bytes a step in rows of 30) at 0.004 to 0.008 steps a frame (about 45 bytes a frame on average, 5,500 in the worst frame), and each step is held to the original's time anyway, so a faster copy gains nothing; rows of 30 bytes are per-row jobs, below the crossover (lesson.blitter-tiny-copies-cpu, lesson.blitter-hardware-benchmark: per-row jobs lose). Views are polygon span fills by LD (HL),A, not block operations.
- Build's own bytes: 0xFFF5-0xFFF6: written by 0xC206-0xC20B, 0xDEB1-0xDEB2; read by 0xFFF4-0xFFF4, 0xDEB1-0xDEB2: the address in the interrupt jump, the build's interrupt wrapper in place of the game routine 0xBD7E, which it calls
- Pace start: 384-391:2; 816:ENTER; 883:ENTER; 1493-1499:0; 1820-2220:8; 2320-2326:0; 2360-2366:B
- Pace keys: 7
- Pace pass: 0x83B1
- Design asks: effects
- Plain .nex: `convert` on the .z80 of the SZX start state with `--tail 0x5B00` (see Snapshot and start).
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Owner words for the route (addendum of 2026-12-20, PROGRESS.md: sir_fred / avalon / ant_attack / the_sentinel to bulk with it, "Yes, all four"): "a goal is also to improve game smoothness. Refer hard drivin, castle master as two examples"; "to be clear, ANY game should be able to be improved, regarding ''faster computer turns'' - incorporate those types of speedups into an option in the NXC".
- Speed revisit: 2026-12-27, pace 0.9882 (simulator; emulator 1.0000) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-27, checklist a-h passed (a, b, f, g, h); c, d, e not applicable (a route with no sprites); 4 moments, pace 0.99 (simulator; emulator 1.0000); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-27, B2 passed on the agent-judged look (4 moments, pace 0.99 (simulator; emulator 1.0000); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Hooks (asm/the_sentinel_hooks.asm, 927 bytes): code and state in RAM page 24 at slot 1 (a copy of the 48K ROM's 0x2000-0x3FFF with the hooks in its 0xFF span from 0x386E and the state at 0x3CC0-0x3CFF; `ram_slot1_after_alt`); alt ROM image 1 = Sinclair's ROM whole (slot 0); tail at 0x5B00 (written first by the game), printer buffer put back after NEXLOAD.
- e_view (local.view.entry 0x9DA5): the renderer from 0x9DA8 at 28 MHz; at its return the lines it took x this machine's own ratio (V_CAL, measured once at the first view with code of the renderer's share of memory reads: 0.22 to 0.24 a T in every view) less what it took = the lines owed (V_DEBT); the ratio includes the 2.3 % the ULA adds to a view on a 48K. The title landscapes (return 0x84C8) owe nothing. Option byte v_quick: nothing owed.
- e_main (local.main.call 0xB2BC CALL 0x8309, local.main.jump 0x83AE JP 0x8309: only their address patched; no other way leads to the main loop's start, checked at every pass of the replay): waits the owed lines out with the game as it draws (0x60E4 = 0x80, its interrupt routine takes no command), then goes to 0x8309. A letter key down at its start or pressed in it ends it, the rest stays owed: the original's loop starts then and takes it. If the keys were up before it, or none is down at the wait's end, isr_w sets 0x6051 = 0x40 ("seen up") at its first go in the loop, without which 0x7623 refuses U. Turn keys do not end it.
- e_step (local.pan.step.call 0xB30B): the click 0x8D03 at the caller's speed, the body 0xB3C9 at 28 MHz, started at line 192 or later, the step held to its time on a 48K by mode: left 125,800 T, right 126,300, up and down 107,550, up / down at 7 steps left (new rows through 0xB599) 199,000 / 236,500. The recording's plain T count (106,821 to 224,177) leaves out the ULA's share of the memory accesses, 5 to 18 % in a step that copies the screen. The last step (0x60C1 negative: RET M) is not held. Option byte v_fast: not held.
- e_fill (local.colour.fill 0xB957): the fill of all colour cells that hides or shows a full view starts at line 192 or later (85 lines, ahead of the beam); its wait is taken off the owed lines; 0xB956 is stored before the wait (the interrupt routine reads it).
- isr_w (local.irq.install 0xC206: the operand 0xBD7E -> isr_w): its own work at 28 MHz, the game's routine at the game's speed; keeps the main-line clock (lines, the routine's own left out: V_ACC, V_SEG), selects NextREG 7 again. No interrupt line is assumed (248, HDMI 256, 60 Hz 224).
- R kept at every return to game code (patch.preserve-r): the game reads it (0x8A80, 0xBA98, 0xBC90, 0xBC93). An interrupt taken inside a hook (the waits) adds its own fetches to the hook's copy: isr_w looks at the interrupted address; the copy is read and put back in getr / setr only, whose few open instructions isr_w knows.
- Disposition: no open calls (survey/open_calls.json empty); every site is in docs/sites/the_sentinel.json.

## New features
- New feature: Whole pictures while turning and looking
- New feature: Quick turning (option)
- New feature: Fast slide (option)

## Verify (B2)
- The player's pace (goes for each enemy turn against the original, 1.00 = the same; the enemies' clock 0x83B1 runs with the time a go takes):
  - Over the recording (`looks()`, every view, wait, fill and step): 1.00 (0.996 over 20,000 frames: 184 views, 175 waits, 33 fills, 1,160 steps; the original's times with the ULA's share). The verify fails outside 0.97 to 1.03 in a window and outside 0.99 to 1.01 over all together; "Quick turning" is a negative control and fails it. 24 sections from the middle of play (2,000 frames each): 0.992 to 0.997, together 0.995; the 0.3 to 0.8 % are the hooks' own lines, no kind of play is worse.
  - In an emulator with the ULA's share, every go by itself, the same keys on both sides (21 turns left, 10 looks down): 1,333.9 frames in the original, 1,336.9 in the default build (0.998), no go more than a frame apart but the one across the change of keys.
  - "Quick turning" gives about 1.6 times the goes for each enemy turn (free play in the simulator, 73 goes: an enemy turn every 20 goes against 12).
  - A tap of about 6 frames turns the view, the original needs the key held until the strip is drawn (about 28 frames); the next turn can start no sooner than in the original.
- auto (quick 2,000 frames): IDENTICAL (6 views, 3 waits, 8 pan steps, 1,615 interrupts), both options and their pair too; units at the four speeds and at a slower 28 MHz (6.5 x): 93 cases, 15 of them an interrupt inside a wait or while a hook holds R; negative controls 9 of 9 caught; ROM paths pass; boots OK (five builds, with and without NEXLOAD). 20,000 frames: IDENTICAL. 200,000 frames once, an earlier build of the same day (before the R and hold changes): IDENTICAL.
- Visible colour cells: method: after every view the 768 screen colour cells of the build against the original after the same view (the memory compare of every byte either side wrote); 4,608 cells checked after 6 views; 0 hold a figure colour; the original had 0: the smoothness route converts no figure, the game draws in its own colours and no view writes a colour cell (0 written).
- Pace and blitter (per hook, the Next model, 3.5 MHz T, 20,000 frames; the original's T without the ULA's share): interrupt 0.909 a frame, original 3,395 T, build 3,888 T (x 1.145), worst 16,208; pan step 0.058 a frame, original 108,197 T, build 126,458 T (held to the 48K's 107,550 to 236,500), worst 238,302; view 0.009 a frame, original 2,406,214 T, build 302,224 T (x 0.126), worst 3,036,045, the rest waited out at 0x8309. Block moves: the pan step's column shift only (about 5,500 bytes a step in rows of 30); views fill spans by LD (HL),A.
- R at every return from a hook against a count of the game's own fetches (free run, 6,000 frames: looks, turns, new views; an earlier build with the same R code; 3,600 frames on this one): no wrong one in 1,000 and more returns; the build before: 150 wrong in 3,600 frames.
- Whole pictures, frame by frame in an emulator with the beam (paused after each frame, the picture against the RAM before and after it): turning, looking up and down, an object made (the original's own dissolve), a robot changed, a U-turn, hyperspace, absorbed, the landscape and code entry. The default build and both options: every step of a turn and every change to or from a new view is a whole old or a whole new picture (0 torn). The original over the same script: 26 torn frames, 24 of them in two looks down. JNext pictures (4,900 frames, every frame of one look down): the same. Landscape won: not reached.
- Divergence check: 1,438 passes from frame 2241 on, turning left with the sights: timing only, 0 unknown, R equal at every one. It needs the line of the build's own bytes: the game's set-up fills in the interrupt jump at 0xFFF4 with the build's wrapper.
- The start keys of the pace runs leave the sights on in every build (a `0` that falls into a drawing is lost, and then one side turns with the sights and the other without: 105 against 45 frames a go, read as a pace) and hold "look down" to its end in both (until 2100 the original fitted in one look more than the build and the look compared two heights; from 2180 the screens are equal), then sights, B (the clock 0x83B1 starts with the first command); the recording's own taps of one frame were lost in the build when they fell into a wait.
- Pace: the emulator figure above, 0.998, is the one to use. The toolkit's simulator runs the original without the ULA's share, so it shows the build as slower than it is: 0.965 with the start keys here (1,345 clock ticks against 1,394), 0.91 while turning without a pause. The clock 0x83B1 ticks once an interrupt but once a step while sliding: it measures the enemies' time, not the player's.
- Look moment 1: the same bare dotted ground, looked down to its end, on both sides; no sights on either; the three icons and the empty bar at the top the same, nothing left behind
- Look moment 2: the same ground with the bright corner at the top right on both sides, the sights at the same place; top row the same, nothing left behind
- Look moment 3: the same ground under a bright strip, the sights at the same place, one step of their blink apart (a closed cross in the original, an open one in the build); top row the same, nothing left behind
- Look moment 4: the same ground, strip and sights on both sides; top row the same, nothing left behind
- The recording is 4,400,283 frames (about 24 hours of play): the full replay (B3) is long; the record's minutes are an estimate.

## Lessons
- [kb lesson.game-clock-ticked-by-draw-loop: e_step] failed (B1): one hold target a pan mode was not enough: the up / down steps at 7 steps left compose new rows through 0xB599 (186,777 and 224,194 T against 95,5xx) and ran unheld-short (12,278 T); a target keyed by mode and by that step fixed it.
- [kb lesson.isr-hook-restore-interrupted-speed: isr_w] failed (B1): an interrupt wrapper whose own entry and exit ran at the caller's 3.5 MHz cost x 1.40 of the original routine a call; doing the wrapper's own work at 28 MHz and switching to the game's speed only around 0xBD7E brought it to x 1.17.
- [kb lesson.szx-snapshot-convert-to-z80] worked (A1, B1): an SZX snapshot must be written as a .z80 before `convert` and before the ROM path check: both read it as a version 1 .z80 and fail with "48K block is too short (N bytes)"; the engine converts it (SkoolKit Snapshot.get, write_snapshot) and points the ROM path check at the .z80.
- [kb lesson.game-clock-ticked-by-draw-loop: e_step] worked (B1): the pan step held per mode to the recorded body time keeps the step x 1.011 of the original with the body at 28 MHz; up / down steps that compose new rows are 2 to 2.3 times longer and need their own targets.
- [kb lesson.look-align-moments-by-progress: evidence extended with The Sentinel] worked (B2, 2026-12-22): pictures that differ at the look's moments were settled by saving every frame's screen of both sides and finding the build's picture among the original's: equal at another frame is further on, not a fault.
- [kb lesson.game-clock-ticked-by-draw-loop: evidence extended] failed (B2, 2026-12-23): the notes explained a different energy count without counting it, and were wrong; writes by address (player 0x7ECC, enemy 0x9221) and keys that follow the picture settled it.
- [local: passes inside a view, this game's renderer call] process (B2, 2026-12-22): a hook that calls game code keeps its return address on the stack, so a pass inside that code never matches (SP 2 lower) and reads as unknown: take a pass address outside every hooked routine.
- [kb lesson.game-clock-ticked-by-draw-loop: e_main] worked (B2, 2026-12-23): views drawn sooner gave the player 1.6 times the goes for each enemy turn; the saved time (measured time x the machine's own 28 MHz ratio) waited out before the next command gives 1.00, and the picture is still there sooner.
- [local: R of interrupts taken inside a waiting hook, this game's isr_w and getr / setr] failed (B2, 2026-12-23): a hook that reads R, waits with interrupts on and writes R back drops every fetch of the interrupts in between; 150 returns to the game in 3,600 frames had a wrong R, every held pan step among them, noted as harmless before they were counted. A free run that counts the game's own fetches found it; the wrapper adds them now.
- [local: hold targets of this game's pan steps, es_t] failed (B2, 2026-12-23): targets taken from a replay's T count were 5 to 18 % short, because the plain simulator leaves the ULA's share of memory accesses out and a pan step copies the screen; the contended simulator gave the real times, go by go times in the emulator proved them.
- [local: a wait with the keys shut, e_main] failed (B2, 2026-12-23, build 6591c93a, found by the tester): a key pressed in the wait was old when the main loop began: U lost while held. First repair, the interrupt routine let at the keys in the wait: presses right, but the sights walked on and a held turn took 0.81 of its time; dropped. Then the hook looked for new presses only (002e74f0): one begun while the picture slid was lost. `key_cases` tests all three beside the original
- [kb lesson.game-clock-ticked-by-draw-loop: pan loop 0xB31B] process: a game clock that a drawing loop ticks once per step (here the pan) runs faster when that loop runs at 28 MHz; hold those steps to their original time while the other renders run free.

- [local: windows of a long recording, looks()] failed (full verify, 2026-12-28): 17 of 24 sections from the middle of play failed, all by the check. The first view of a section (it measures the machine) was left out while its wait was counted: 0.64 to 0.99 read for 0.992 to 0.997. The unit cases called sound at 28 MHz a fault where the game itself runs at 28 MHz. A section with no new view or no pan cannot catch a fault in that hook. Now both sides of that view count, an OUT (254) must run at the game's own speed, and hooks that never ran and planted faults are judged over all windows.

## Friction
- reuse: [local: probe_a1/tsplit.py, a T split by innermost known routine with the ISR apart, written for this game's renderer list; a shared form would take the routine list as arguments]
- retries: [repair: a very long recording needs a check that ends in hours] the replay of 4.4 million frames held the last check up for days, now played in parts and by sample; the look's start keys that never reached play and a stray branch file were ours
- environment: [local: `convert --rzx` analyses the whole recording (4,400,283 frames, hours) with no --stop; stopped and replaced by a 30,000-frame write-first scan and `--tail`]
- hand-rolled: [kb lesson.szx-snapshot-convert-to-z80] the SZX to .z80 step, by hand with SkoolKit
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
- 2026-12-23 second build: the original's pace as the default (time given back), pictures whole, options Quick turning and Fast slide; B2 again.
- 2026-12-28 the full verify's section failures judged: faults of the check, not of the build; the check repaired, the .nex files unchanged.
