# majikazo (48K, single-screen tile maze game: figures OR-blitted straight to the ULA, ink-painted by attribute)

Techniques: `patch.ink-rectangle-sprites`, `patch.pixel-ownership`, `patch.preserve-r`

## Next session
Stage: 3 build done (hooks, engine, verify, record); full verify in progress or stamped, see the record. Next: owner play of the build (JNext or a Next), the floating-bus wait.
Inputs: snapshot + human RZX (150,708 frames, no autosaves); sites table docs/sites/majikazo.json.
Open: the floating-bus frame wait on hardware (the bus itself works on a KS3 and two N-Gos: tools/hwtests floatbus, 2026-12-29; this loop not run), later rounds / game over / high-score entry (see "Not covered").

## Snapshot and start
48K, PC 0xFDFD in RAM (IM 2 vector target, game running, not a loader), DI, I = 0xFE, SP 0xFFFE. Plain game.nex boots in simulation.
Start-up tail: default 0x5B00 (printer buffer); 0x5B00-0x5DFF is write-first over all 150,709 frames and the game clears
0x5B00-0x5FFF itself at 0x8ED3, so the default is safe for this recording.

## Measured facts (whole recording, 150,709 frames, unless a smaller probe is named)
- Model: figures are OR-blitted (or AND-mask/OR) straight into the ULA screen, no back buffer, no scroll (single-screen maze), then
  ink-painted over their cell rectangle by 0x90C9 (AND 0xF8 / OR ink; paper and bright kept). Erase = dirty-cell tile redraw: 0x9742 appends the
  cells under a figure to a list, 0x9692 redraws them from tile data. Depth = draw order (a masked figure cuts what was drawn before it).
- One pass of the main loop (0x869F) is one frame: 24,531 of 24,589 passes in frames 1-30,000 last exactly 1 frame. The pass ends in a
  floating-bus wait (0x86FF / 0x8706). Pass work (8,000 frames) median 33.9 kT, p95 51.6 kT of 69,888 T. The draw phase ends (0x86B4) at T 6.6k (median) to 15.6k (p95) of the next frame.
- Figure sinks: wrapper 0x9494 (PUSH AF BC / CALL 0x9326 / POP / JP 0x90B8) took 180,056 plots: player 125,566 (AA21, ink 7), object 40,755 (ADF3, ink 2-7 varying), BA7D routines 13,728 (ink 2-7), 7 from 0x8D5D.
  Queue 0xB0FE took 326,706 records (inks 2-7: six enemy kinds), flushed by 0xAF1F (127,533 flushes; AND/OR blit then 0x90C9 paint). Partial player 0x94DA: 1,513 calls with A = 16,14..2 rows (the player shrinking), always x and 7 = 0.
  Static callers of the wrapper: AA40, A9E7, AE09, B618, BAA2, BAAD, BABB; A9E7 and B618 never ran. 0x949E, 0x9508, 0x94A8 have no caller.
- Spawn marker: CALL 0x9326 at 0x8A70 (25 calls) and 0xB28D (4 calls, frame 41,576), each followed by an ink paint into the attribute buffer 0x8000 (0x9166); the survey's "HUD item".
- Figures per pass: wrapper plots max 4, queue adds max 5 per pass (flushed next pass): at most about 9 sprites at once.
- Images: 16x16 pixels, 3 bytes per row, 8 pre-shifted versions (shift = x and 7). OR family 0xC248-0xD7A8 (154 pointers seen), masked family 0xD844-0xF2A8, 6 bytes per row (data, mask) x 3.
  Unshifting (row << shift, keep bits 23..8) is exact for all 68 OR and 70 masked pointer/shift pairs seen in 30,000 frames; they are 12 and 14 distinct 16x16 images.
- Pixel / attribute READS for gameplay: none (not a blocker). Readers are the plotters' own AND/OR read-modify-write, the ink painter's own read-modify-write, the decompressor's LDIR back-references (0x8EB8, setup screens),
  CPI as a counter (0x967C, 0x8EFB, 0x9660; flags Z unused) and the title screen's attribute colour cycle (0x881F, title only).
  Skip probe (routine_skip.py, 4,000 frames, 2,952 updates, recorded R and IN fed): skipping CALL 0x86A8 (player draw), 0x86AB (flush), 0x86A5 (object), 0x86B1 (BA7D) leaves game RAM identical outside the screen
  except the routines' own saved-SP operand (0x9491, 0xB0D8), registers identical at the next pass. An attribute shadow is NOT needed.
- R: read as data by the RNG at 0x8F1E (LD A,R; ROM word at R); IFF idiom only at 0x9953 and 0x9669.
- ROM: read only below 0x1500 over the whole recording (RNG table at 0x0000-0x00FF via 0x8F0C/0x8F0E; sound code at 0xFA32, 0xFB16 reads 0x1300-0x14FF), never executed or written. The alt ROM 0x2000-0x3FFF is free for hooks and hook state.
- Interrupts: passes run with interrupts off; 15,949 interrupts in 150,001 frames, only in HALT waits (title, menus, windows).

## Design (decided 2026-12-13, owner defaults of 2026-12-10)
Every in-pass figure becomes one 16x16 hardware sprite at pixel (x+32, y+32); plots are noted, not drawn, and the sprites are set once per pass at the end of the draw phase.
- In-pass flag: set at 0x86A2 (draw begin), cleared at the commit. Plots made outside it (spawn marker, the 0x8D5D transition draws, unreached paths) run the original code: figure and ink stay on the ULA as today.
- Wrapper hook 0x9494: record (image, shift = x and 7, x, y, ink), skip plot and paint (callers ignore the registers: skip probe). Partial hook at 0xAA60 and 0xAA6D: same with a row count.
- Flush hook 0xAF1F: record every queued record, draw nothing. Commit at 0x86B7 (the CALL of the queue reset 0xB0F3; the hook tail-jumps to it). The three NOPs at 0x86B4 are NOT used: the game itself writes CALL 0x8D5D there for a one-shot redraw: sprite i = list entry i in draw order (later in front), the rest hidden.
- Patterns: 4-bit, built on first use from the unshifted image (masked family: data bits only), cached by image pointer; colour by sprite palette offset = ink, so one pattern serves every ink.
- Colours (owner default one per figure type; proposal = the game's own ink, bright, over the blue floor): player white (7); objects and enemies by ink 2 red, 3 magenta, 4 green, 5 cyan, 6 yellow, 7 white. Ink 4 (the most frequent enemy) sits on green floor dots; the owner may want another.
- Scenery, HUD, score, text, tiles and the spawn marker stay on the ULA. Sprites hidden at pause (0x872E), windows and screen set-up (0x8E27 callers): no pass runs then, so the commit never refreshes the list.
- Rejected: attribute shadow (no gameplay reads), scratch-redirect (no back buffer), xor techniques (OR/AND blits).
- Hook time: about 0.4 kT per note and 2.5 kT for the commit against 8-9 kT the original spends per pass on these plots; the pass gets faster and the floating-bus wait absorbs it.

## Build decisions (stage 3)
- Hook state: a RAM page (NextReg 0x51 = page 24, slot 1, no alt ROM) holds the hooks, the list (16 entries) and the image table; the game never reads ROM from 0x2000 up. The first 64 sprite patterns sit in the stub bank's upper page, the rest after the setup block (the stub bank keeps 0xDE00 for the automap code).
- R: not preserved (documented exception to patch.preserve-r). The skipped plots change R, which the game's random numbers read; the verify replays the original game, so the recording is not affected, but a play on a Next differs from the original's random sequence.
- Floating-bus wait (0x86FF): unmeasured on hardware; the hooks only shorten a pass, but if the wait is skewed by the sprite engine the game's pace changes. Not fixed.
- Colours (sprite palette offset = the game's ink): player white, ink 2 bright red, 3 bright magenta, 4 ORANGE (the game's green sits on the green floor dots), 5 bright cyan, 6 bright yellow, 7 white.
- Pause and windows: the interrupt hook (0x9870 entry) hides every sprite when sprites are shown; interrupts only fire in HALT waits (menus, windows, pause). Probed in the replay: 995 interrupts, all compared; the one-shot redraw effect (0x8D5D) runs a HALT inside a pass once.
- Figures the hooks refuse (outside a pass, caller not the main loop, x over 240, y over 176, unknown image, more than 16) stay on the ULA with the game's own paint.
- Partial player (0xAA60) and flush use A'F' as plotter scratch: not compared.

## Not covered by the recording / not verified
Wrapper callers A9E7 and B618 and the other plotter variants never ran (unit cases only prove the fall-back); rounds, enemies and objects beyond those the recording reaches; game over, high-score entry and pause were not looked at in detail; the opaque outline round the player is not done (the sprite is the figure's own bits);
hardware: the floating-bus wait (IN A,(0xFF)) is not run on a Next, and the whole game depends on it (the bus itself works on a KS3 and two N-Gos: tools/hwtests floatbus, 2026-12-29).

## Lessons
- [kb lesson.probes-routine-skip-and-pacing: Majikazo] worked: replaying with each whole draw CALL skipped (0x86A8, 0x86AB, 0x86A5, 0x86B1) and comparing game RAM outside the screen answered "does the game read what its figures draw" in minutes (2,952 updates; only the routines' own saved-SP operands differ), where listing reader PCs alone needed interpretation. Applies when the draw routines are called from one loop; not when a figure routine's registers or flags are consumed.
- [kb lesson.caller-return-address-identifies-figure: Majikazo] worked: three plotter families turned out to be one wrapper (0x9494) plus one queue flush (0xAF1F); hooking the shared sink covers every caller, and the return address at the wrapper told player, object and BA7D figures apart (180,056 plots). Read callers by return address, not by the plotter alone.
- [kb lesson.check-patch-sites-for-self-modification: Majikazo] failed: the planned commit site, the three NOPs at 0x86B4, is rewritten by the game itself (it writes CALL 0x8D5D there for a one-shot redraw), so a hook placed there would be overwritten. The commit hook moved to the CALL of the queue reset (0x86B7). Logged as cause wrong-hook-site (one of the 2 stage 3 retries). Check every planned site for writes during play before building.
- [local: first full run failed on partial-figure plots below the play area] failed: the first full replay failed on the partial player path (0xAA60 / 0xAA6D), which skipped the x and y bounds the other hooks apply: 224 events had y over 176. The fix was the bounds check in the partial hook; the second full run passed. Logged cause: verifier-mistake. Only the full recording reached it. Warning sign: a second hook entry for the same figure family needs the first entry's refusal rules too.
- [card patch.preserve-r §Did not work when] failed: R is read as data by the game's RNG (0x8F1E, LD A,R) and the skipped plots change R, so exact R preservation was not applied: a documented exception (the verify replays the original game, so the recording is unaffected, but a play on a Next differs from the original random sequence).
- [local: skip probe also showed the draw routines' registers are unused] process: the same skip probe showed callers ignore the registers the draw routines return, so the hooks may drop them; A' F' (plotter scratch) is not compared in the partial and flush events, a stated gap.
- [tool tools/hwtests/floatbus.asm] worked: port 0xFF gives the ULA's bytes on a KS3 and two N-Gos in 48K timing, as this game's wait needs; the loop itself was not among those run

## Design changes
- The commit hook moved from the three NOPs at 0x86B4 to the CALL at 0x86B7 (queue reset 0xB0F3; the hook tail-jumps to it) because the game rewrites 0x86B4 itself for a one-shot redraw. The stage 2 hook list had planned 0x86B4; the game's own write there was the sign it was wrong.
- The partial player hook gained the same x and y bounds as the wrapper hook after the first full run (see the failed lesson above).

## Friction
- reuse: [none: survey and shared probes reused as they are]
- retries: [local: the commit site and the partial path are this game's own] 2 in stage 3: wrong-hook-site (commit moved behind the game's self-modified NOPs) and verifier-mistake (partial-figure bounds, found by the first full run); see the failed lessons
- environment: [none: no environment lesson]
- hand-rolled: [local: scratch probes for screen reads by PC, figure census and pass timing, not worth keeping]
- scratch: [none: scratch kept outside the repo]

## Technique use
- patch.ink-rectangle-sprites: helped: the ink-over-rectangle model matched the figures; colour comes from the owner default instead of a clip window
- patch.pixel-ownership: used: only its probe; the skip probe showed nothing reads figure pixels, so no ownership handling was needed
- patch.preserve-r: no help: R feeds the RNG and the skipped plots change it; kept as a documented exception, not applied (see the card lesson above)

## Lesson use
- [none: survey list only]

## Stage log
- 2026-12-08 stage 0 (intake from existing survey): about 0.1 h, about 14 tool calls.
- 2026-12-08 stage 1 (design question drafted): about 0.1 h, about 18 tool calls.
- 2026-12-13 stage 2 (analysis: drawing model, screen-read check (none), design, sites table (no engine yet)): about 1.3 h, about 95 tool calls, 0 user rounds, usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-13 stage 3 (build: hooks asm, engine module with verify, units and negatives, record; commit moved behind the game's self-modified NOPs; partial-bounds bug found by the full replay): about 6 h, about 160 tool calls, 0 user rounds, 2 retries (verifier-mistake, wrong-hook-site), usage not measured.
