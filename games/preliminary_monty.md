# Preliminary Monty (128K, flick-screen platform game, Monty Mole prequel, 2009)

Techniques: `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: beta released (B2 passed 2026-12-21); played on a KS3 by the owner 2026-12-22, build 1e12ae9d. Next: a later rebuild with one fixed colour per figure (the figure now takes the ink of the cell under it), the paint parts and the `No figure outlines` option; then B3 (the full replay). Any rebuild is untested on hardware again. Inputs: preliminary_monty.z80 sha256 c12341f47692, preliminary_monty.rzx sha256 0737f16eed7b. Start with: `python tools/marks.py flags preliminary_monty`.

## Hardware
- 2026-12-22, KS3, preliminary_monty_sprites.nex 1e12ae9db3d141e3a7d17943b1301884: pass. Owner: "preliminary monty plays well".
- Known point, kept as tested: the figure's colour is the ink of the room cell at its middle line (`- Default 4:` below), so it can change as the figure moves. The rule since 2026-12-22 is one fixed colour per sprite.
- Not judged by the B2 look: the player's colour, the gaps between limbs, a see-through effect of the original.
- In doubt: the stamp counts `outline-1px-4way` as met, from the B2 look's item c of 2026-12-21; a scan of the simulator's pictures on 2026-12-22 found diagonal outline pixels. Check it at the rebuild.

## Snapshot and start (0b)
128K; PC 42405 (0xA5A5); IM 2, DI, I = 0xA6; up to 36 bytes below the interrupted SP; border 0. Plain: preliminary_monty.nex: tail at 0x5B00 (printer buffer never used by the game); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
- Start-state warnings (survey): snapshot may be taken mid bank swap: BANKM (0x5B5C) says bank 0, 7FFD has bank 7: saved between a 7FFD write and its BANKM copy, or the game keeps no BANKM. Handled by: not yet (stage 1): the game double-buffers (7FFD bit 3 flips at 0x6F62) and pages bank 7 at C000; A1/B1 name 0xC000+ sites by bank (bankN:0xADDR) and read them through bank128.view.

## Suitability and coverage (stage 0)
- Moving figures: yes. preview.png shows Monty, rolling/flying enemies and items moving over brick-tile scenery in 8 rooms; survey: pixel memory redrawn through 100% of 300 s.
- GATE: OK - every CALL site to the top plot routines in code that ran was reached (open_calls.json: no sites).
- Open calls: none.
- Coverage: human recording, 165,623 frames (55 min); first look 15,001 frames, 5,009 bytes executed; UNPROVEN 0x681A (names 0x4800) and 0x7221 (names 0x5800) never ran.
- Snapshot code: the clean dump (tap2sna 128K load of the file to process, stopped in the BASIC loader at PC 23316) differs in 1,047 code bytes: the game is still packed there, not compared.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xA51F (with 0xA53E) is an unrolled screen copier (192 T a call, 2.37M pixel bytes): it copies the back buffer 0xB8C0-0xBFFF region and cell strips to the screen; 0xF606/0xF633 (from 0x66C4/0x66AB, once a frame) and 0xF764/0xF7CE (via 0xF741/0xF7B9) write figure-sized blocks (47-72 bytes a call) into back buffers 0x64C0-0x64FF and 0x6000-0x607F; IM 2 handler at 0xA5A5 pages 7FFD and uses EXX/AF'; double buffer flips at 0x6F62 in 13,521 of 15,001 frames; pace frame-wait; clash CLEAR 5.3% of frames (worst 26 cells).
- inferred: figures are composed into a back buffer and copied to the hidden screen, then the screen flips, so sprites commit at the 7FFD flip (lesson 128k-screen-bank-double-buffer); the copier 0xA51F is the same code as the Simpsons levels' 0x90FE/0x9168/0x9158 (same author), read as a lead only.
- unknown: which of 0xF606/0xF633/0xF764/0xF7CE draw Monty, enemies and items (masked AND/OR or overwrite); whether the game reads figure pixels back; free hook page (slots 0, 1, 4 never touched by the ISR); R reads.

## Patch plan (STANDARD 4-5)
- Routine 0xA4F3: figure plotter. Evidence: 0xA50C LD (DE),A
- Routine 0xA54D: erase. Evidence: 0xA566 LDI
- Routine 0xA51F: character printer. Evidence: 0xA520 LD (DE),A
- Routine 0xA53E: character printer. Evidence: 0xA53F LD (DE),A
- Routine notes:
  - 0xA4F3: Masked AND/OR (LD A,(DE) / AND (HL) / OR (HL)), 3 bytes a line, B lines (Monty 24 from 0xF630, enemies 16 from 0xF7B6), mask/graphic byte pairs at HL, screen line from the row table at 0x766E plus the back screen's high byte (operand 0xA4F9, set at the flip 0x6F4E).
  - 0xA54D: LDI from the clean scenery copy (H + 0x68) to the back screen (H + 0x98, operand 0xA561), 3 bytes a line; called from 0xF648 (Monty) and 0xF7E9 (enemies) with the box saved at plot time (0x64EF/0x64F1, IX+8..13 per buffer).
  - 0xA51F: 8 lines of one 8x8 tile (INC D), callers 0xA576/0xF5D5/0x754B/0x757F/0x72BC: room tiles, HUD and the cell-aligned moving platforms of the draw list 0xF58B (types 16-19, 21).
  - 0xA53E: 4 lines of a tile (0xA57E strips, draw-list type 16).
  - 0x6F38 (the flip, no screen write: OUT (C),A at 0x6F62): the double-buffer flip (7FFD bit 3), the back-screen operands set first (0x6F4E-0x6F58); the figures of a frame become visible here.
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0x6F62 OUT (C),A flips the shown screen after both figure passes; sprites listed at each 0xA4F3 entry are committed at the flip, the old set shown until then). Rejected: patch.pixel-ownership (no screen reader of figure pixels is needed: the game's own drawing stays, sprites lie on the figure's own pixels), patch.ink-rectangle-sprites (render.paints_figure_attributes false: no plotter writes 0x5800-0x5AFF, survey attr bytes 0).
- Design: the game's memory and both screens stay the original's; each 0xA4F3 entry (own sites 0xF630 JP and 0xF7B6 JP) notes the shape (HL, B lines) and the place (DE row/column) and lists a solid sprite (inside the figure mask, mask surround in the paper colour where needed); the list is committed at the flip 0x6F62. Moving platforms, items and HUD stay on the ULA (character printer). R is read by the game (0x68DD LD A,R): hooks keep R.
- Blitter evaluation: CPU: 620 bytes a frame mean (worst 1,280: Monty 512 + 3 enemies 256) sent to the pattern port one byte per OUT, each byte made from two table reads ORed (EXPG/EXPM), no block copy or fill in either hook (0 bytes in LDIR/OTIR blocks); below the crossover: a computed stream is not a copy the DMA or blitter can do (lesson.blitter-tiny-copies-cpu).
- Colours: Monty: his most common on-screen colour (white ink over black-paper cells in the recording); enemies: each enemy type its most common on-screen colour; measured from the recording at B1.
- See-through: no (masked AND/OR: the original's mask hides what is behind a figure).
- Figure outline: mask: without outline pixels beyond the mask; the game's own mask gives the paper-colour surround where a figure meets its own ink (contrast measured at B2).
- Design asks: none
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-21, checklist a-g passed (a, b, c, d, e, f, g); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-21, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, <their words>` line clears it
- Speed revisit: 2026-12-22, pace 0.9977 unrounded (emulator meter, busy third; whole run 1.0001, quiet third 1.0029): below 1.00 of the original by the unrounded rule (the runner prints 1.00 and sets no flag); passes the 0.95 minimum; the plot hook (6,121 T a call at 28 MHz) is the place to make faster

## Build (B1)
- Hooks: alt ROM image 1 at 0x2800 (the game pages ROM 1 in every 7FFD write and never runs ROM code); state page (page 21) at slot 4 while a hook runs: the IM 2 handler pages 7FFD, which gives slots 0-1 to the ROM, but never touches slot 4 (survey isr_slots 2/3/5/6/7), so hooks keep interrupts as the game has them. Figure graphics lie in slots 3, 4 and 5 (recording: 15,341 Monty plots from slot 4): each graphic line is read with page 4 mapped back.
- Sites: local.plot_monty (bank7:0xF630) and local.plot_enemy (bank7:0xF7B6) JP e_plot instead of JP 0xA4F3; e_plot lists the figure (DE graphic pairs, HL row table entry: line = index - 32, C column, B lines) as 16 x 16 4-bit sprites (2 x 2 for Monty, 2 x 1 for an enemy) in the pattern half no sprite shows, then JP 0xA4F3 with every register as at entry. local.flip_out (0x6F5F, LD BC,0x7FFD / OUT (C),A) JP e_flip: the game's OUT, then hlib_commit (5-byte attributes), back at +5.
- Pixels: graphic bit = ink (palette offset = cell ink + 8 x bright, nibbles 1 and 3), cleared mask bit = black paper (nibble 2) on black-paper cells, else transparent (the ULA's own paper shows); colour cell = the figure's middle line, column + 1; ink = paper takes the opposite ink. Tables EXPG/EXPM (byte -> 4 pattern bytes) in the state page.
- R: DELTA_P 119, DELTA_F 118 (hooklib.r_check from the first replay). Speed: HLIB_SPEED_IN_SP / OUT_SP (the caller's NR 7 kept).
- Quick build (2,000 frames): plain and sprite .nex boot OK; verify IDENTICAL (2,981 plots, 1,862 flips, 765,485 sprite pixels compared, at most 6 sprites); unit 24 cases at 4 speeds PASS; 4 negative controls caught.
- Untouched areas (scan, whole recording 165,624 frames from the start): 0x5B00-0x5BFF never read or written; 0x0000-0x3FFF never written, only 0x0000-0x0007 read (the tile printer 0xA51F, 18 times: ROM 1 bytes as a tile), which the alt ROM image keeps as Sinclair's ROM 1; hookdiff (no recording) PASS at the flip site, 36 variations.
- Hook cost (pace risk for B2): e_plot 6,121 T (3.5 MHz T) a call, e_flip 576; extra a frame mean 9,625, worst 23,745 of 70,908. Most of it is the per-line page switch and table lookups of the pattern build; B2 measures the pace (target 0.95) and may cache Monty's patterns or read a figure's graphics in one page switch.

## Pace and look (B2)
- Pace start: 20-24:R
- Pace keys: P,M
- Pace pass: F5B1
- Pace inputs: the snapshot is in the title walk-through ("PRESS R TO START GAME"), which runs the same main loop as play (0x66CB, after the frame HALT at 0x66CA, from frame 1); R starts the game. The pass is 0xF5B1, the draw list's platform-type test (0xF58B), once an update in the first play room and never in the title (dry run: 0 passes without R, 565 with it), so the emulator meter's update count starts only in play. P (right) and M (fire) are the game's keyboard keys (key table 0x73CA: Q A O P M, 5-8 and 0; Kempston port 31 read at 0x73A7); keyboard keys, not Kempston, so the meter's keys reach play.
- Hook numbers (replay, 2,000 frames, T at the hooks' 28 MHz): plot hook (Monty 0xF630, enemies 0xF7B6) 1.49 calls a frame mean (Monty 0.93, enemies 0.56), worst 4; 6,121 T a call (6,111 over the original's JP); pattern bytes a call 512 (Monty, 2 x 2 4-bit) or 256 (enemy), no block operation. Flip hook 0x6F5F 0.93 calls a frame, worst 1, 576 T a call (hlib_commit attributes, 5 bytes a sprite, at most 6 sprites). Worst frame extra 23,745 T (mean 9,625) of 70,908.
- R: the game reads R at 0x68DD (a 72-byte dissolve effect, RES of a random bit): both hooks hand R back as the original's; the HALT at 0x66CA makes R depend on the time left in a frame, so a slower frame can change which pixels that effect clears (cosmetic only, no game logic reads it).
- Look moment 1: first play room (HUD: five yellow hats, the green-red item, the blue-yellow bar), same room both sides; the player figure at the right wall is one solid white sprite in front of the cyan spear tile; nothing left behind, scenery and fire unchanged.
- Look moment 2: same room and HUD both sides; the spear has moved out further; where the original shows the figure's pixels in the spear's cyan (one colour a cell), the build shows the figure solid white in front of it; no holes, no stray sprite.
- Look moment 3: same room, the spear drawn back; the figure is the same solid white sprite at the wall; scenery, ladder and fire unchanged.
- Look moment 4: same room, spear out again; solid white figure in front of the cyan tile, no outline, nothing left behind; HUD unchanged.
- Default 2: met: scenery, HUD, platforms, items and text stay on the ULA: the plot hook runs the game's own plotter after listing the sprite and the flip hook runs the game's own OUT; verify: registers and RAM identical at every hook (2,981 plots, 1,862 flips).
- Default 3: met: depth is the plotter's call order each pass (enemies 0xF741 first, Monty 0xF606 last): sprite numbers in plot order, later in front, as the masked AND/OR plots overwrite in the original.
- Default 5: not covered: no separate sprites-off switch; sprites change only at the flip commit, where a flip with no plot since the last one empties the layer (hlib_commit switches off the sprites shown last time and not now); the title is a walk-through whose figure the original also draws; frames without a flip (about 10% in the survey) keep the last flip's sprites over the unchanged shown screen, and a pause, menu or message window drawn straight onto the shown screen over a live figure was not looked for in the recording
- Default 4: met: one colour a figure, the ink of the room cell at the figure's middle line (the plotter writes no attributes; the visible-colour proof: 23,195 cells checked, 0 with a figure colour, the original 0 because no figure routine writes an attribute).

## Lessons
- [deferred Open: reconsider when a toolkit PR gives the 128K survey memory slices] failed: the A0 survey crashed after 15,000 frames in tile_layer_maps (mem slice on SkoolKit's 128K Memory: TypeError in simrun.py:94); cost ~15 min; earlier warning sign: any 128K recording. Worked around outside the checkout by giving the 128K Memory a slice path for the run; no toolkit file changed.
- [deferred Open: reconsider when check --clean takes a tape or refuses it plainly] failed: `check --clean` given the tape to process crashed (rzx_code_diff: Snapshot.get returns None for a .tap); a clean snapshot made from the same tape (SkoolKit tap2sna, 128K) was taken instead, but it stops in the BASIC loader before the game unpacks, so 1,047 code bytes differ and nothing is compared.
- [none: A0 ran the standard survey only] worked: nothing new beyond the survey
- [kb lesson.7ffd-write-maps-rom-over-slot-1] worked: the IM 2 handler pages 7FFD (slots 0-1 back to the ROM) with interrupts on; the state page went to slot 4, which the handler never touches (survey isr_slots), so the hooks need no DI and no interrupt is lost
- [local: figure graphics can lie in the hooks' own slot] failed: the first plan read the graphic pairs with the state page mapped at slot 4; a probe of the plot sites found 15,341 of 17,638 Monty plots take graphics from 0x8000-0x9FFF; worked: each line read with the game's page 4 mapped back (two NEXTREGs a line); cost one probe, no build
- [local: hook at the JP sites, meet at the plotter entry] worked: both plotter callers enter by JP, so the hooks replace the JPs and the verifier compares at the plotter's first instruction (the original runs one JP): no span to the caller's return, R compared exactly
- [local: pattern build cost decides the pace headroom] failed: the first pattern build expanded each pixel with shifts into 8-bit patterns (9,831 T a plot, worst frame 36,912 of 70,908 T); worked: 4-bit patterns from two byte -> 4-byte tables ORed (6,121 T a plot); cost one build; warning sign: hook T over 5,000 a call in the first replay
- [local: the R deltas come from the first replay] process: DELTA set to 121 first; the replay's registers differ line gave R +2 (plot) and +3 (flip), so 119 and 118
- [kb lesson.bulk-look-no-pass-means-start-keys] failed: the first start schedule (5-9:P, the snapshot already running the main loop) passed the dry run and the measured look items a-g in the title walk-through ("PRESS R TO START GAME", Pedro walking the title rooms); worked: the pictures read before the counted check, start 20-24:R; cost one local look (40 s), no attempt; warning sign: a pass address that runs from frame 1 of a snapshot
- [local: the clash the conversion removes shows in the look] worked: read as the conversion's gain: at every moment the original draws the figure's pixels in the spear tile's cyan where they share a cell; the build shows the figure solid white in front: a difference the look item b leaves out with the figure cells, not a fault
- [deferred Open: reconsider when the emulator meter sends `Pace start` keys by frame] failed: with the main-loop pass 0x66CB (it runs in the title walk-through from frame 1) the meter's start keys are gated on the update count being 0, so R was never pressed and the meter timed the title (ratio 1.00, no warning); worked: a pass that runs only in play (0xF5B1, 0 passes without R in the dry run) and the R press shown in both run logs; ratio 0.9977 in play; cost one JNext run; warning sign: a pass that runs before the last start key

## Open
- Toolkit: the emulator meter gates `Pace start` keys on 0 updates (a pass that already runs before them never gets the keys); for a toolkit PR.
- Toolkit: the A0 survey of a 128K recording crashes in tile_layer_maps (memory slice); check --clean crashes on a tape (snapshots only). Both for a toolkit PR, not this game branch.

## Friction
- reuse: [none: first look at this engine]
- retries: [none: two toolkit faults, neither counted by the runner]
- environment: [local: SkoolKit 128K Memory lacks slices for the survey: a preload outside the checkout gave SkoolKit's 128K Memory slices for the survey]
- hand-rolled: [local: check --clean takes snapshots only, not the tape: clean snapshot made from the tape with tap2sna (128K) for --clean]
- scratch: [none: no scratch scripts]

## Technique use
- [none: A0 survey only]
- patch.display-atomic-switch: used (B1: sprites listed at each plot, committed by hlib_commit right after the game's flip OUT)

## Lesson use
- lesson.7ffd-write-maps-rom-over-slot-1: used (B1: state page at slot 4, not slot 0 or 1; evidence added)
- lesson.128k-screen-bank-double-buffer: used (the survey's double-buffer finding; sprites commit at the 7FFD flip, for A1)

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-22 stage B2 (bulk B2: emulator pace 0.9977 worst, look a-g agent-judged, start keys fixed): about 1.2 h, survey skipped: B2 used the A0 survey.
