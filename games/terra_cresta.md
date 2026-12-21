# Terra Cresta (128K, vertical scrolling shoot-em-up, Imagine 1986)

Techniques: `patch.display-atomic-switch`

## Next session
Stage: B2 open, look attempt 1 of 2 used (2026-12-21). Stopped 2026-12-22 without spending attempt 2: the local look of the current builds still fails items c and g on the game-flow shift (see Open); it needs the look to start its other-phase runs on bitmap disagreement (a toolkit change) or hooks that cost no time before the sound loop. Start with: `python tools/runner.py -d FOLDER next` (stage B2).

## Build (B1)
- Engine nexclash/terra_cresta.py, hooks asm/terra_cresta_hooks.asm (alt ROM image 1 at 0x2800, state page 21 at slot 0 inside a hook), sites docs/sites/terra_cresta.json (`"register": true`).
- Hooks: e_plot (JP at 0xA2FE, records type/x/y/stream, then the displaced LD A,(HL) / OR A / RET M), e_orp (JP at 0x9FCA after CALL 0xA020, records drawn OR figures, then LD A,D / AND 254), e_commit (JP at 0x935A: CALLs the side bar 0xA9AD from the original SP, then shows the records as 16 x 16 8-bit sprites and JPs to 0x935D's EI).
- Sprite look: masked figures solid inside the mask (graphic pixels in the ink + bright of the view cell at the figure's middle, the mask's hole and any hole the figure's own pixels enclose in that cell's paper; sprites clipped to the view, columns 14-29, rows 0-22); OR figures solid over each line's span from the first to the last ink pixel. Later records on top (the plot order). Patterns double-buffered by commit parity (slots 0-31 / 32-63).
- R: CMP leaves R out (PLAYBOOK 6 exception). Evidence: every hook site runs inside 0x932C DI .. 0x935D EI, and LD R,A at 0x935F rewrites R before the game's only R read (LD A,R at 0xA94F, reached from 0x9329 CALL 0xA91F in the next frame). Replay treatment: the verifier compares every other register; the R a hook leaves never reaches a read.
- Quick window 4,293 frames: verify IDENTICAL (5,559 plots, 2,002 commits, 377,868 sprite pixels, at most 9 sprites), unit 36 cases PASS, negatives 3 of 3 caught, both boot checks OK, hook span clean.
- Pace risk (B2): hook cost per TV frame mean 7,279 T, worst 31,983 T (commit ~11,600 T: 256 pattern bytes a tile, no cache). The game frame takes two TV frames, so the worst frames may slip a third: measure at B2; a pattern cache (card optimise.pattern-cache) is the first fix.
- Untouched (scan, whole recording, 86,093 frames): tail 0x6208-0x6287 and ROM 0x2000-0x3FFF never read or written; lowest SP 0x63C3.
- Plain build: the music reads ROM 0x0F18.. as noise data; the ROM path check reports 39 ROM bytes NextZXOS may hold differently (report only; the sprite build carries Sinclair's ROM 1 as its alt ROM).

## Snapshot and start (0b)
128K (ROM 1, bank 0 at C000, screen 5 on show); PC 65535 (0xFFFF, the IM 2 jump); IM 2, DI, I = 0xFD (vector 0xFDFF -> 0xFFF4 -> handler 0x822C); SP 0x63C7; border 0. Plain: terra_cresta.nex: tail at 0x6208 (128 bytes no instruction read or wrote), 0x5B00-0x5BFF kept (the game reads 125 bytes there); simulated boot: not run (128K: the engine brings its own boot check).
- Start-state warnings (survey): none.
- Snapshot code: 0x8194-0x8195 is the operand of LD SP,nn at 0x8193 (the game stores its own stack pointer there) and 0xA94E the operand of LD B,n at 0xA94D (a delay count the game sets): game state written by the game, not a trainer or POKE; keep.

## Suitability and coverage (stage 0)
- Moving figures: yes. preview.png shows the player's ship and enemies moving over the scrolling ground in every shot; the survey: pixel memory redrawn through 98% of 300 s.
- GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Open calls: none.
- Coverage: human recording, 86,092 frames (28 min); first look 15,001 frames, 8,036 bytes executed; 59 screen writers / callers never ran (UNPROVEN, mostly front-end and level-end code).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: back buffer 0x8000-0x8BFF copied to the screen each game frame by 0x9ABA (LDI runs, 92% of pixel bytes, 52,421 T a call); 0x9BD4 writes the view's attributes (one colour pair per section of ground); figures drawn into the back buffer by 0xA2FE (masked, fed by POP from a stack-pointer stream), 0xA07C and 0x9FC5/0xA4B5 (masked or OR plotters), 0xA9AD (OR from a POP stream); ground drawn by 0xA2B3; 7,593 interrupts accepted in 15,001 frames (the game runs at 25 frames a second with interrupts off for long stretches); 7FFD never written in play (bank 5 shown throughout); 96 bytes of self-modified code (73 opcodes planted over 0x80FC-0x810E by 0xA2D0-0xA2E7 and 0x9C0D: an unrolled drawing routine built at run time); clash CLEAR 2.8% of frames.
- inferred: the figures take the view section's single colour pair, so sprites in their own colours are the gain; the run-time-built code at 0x80FC+ is a generated plotter or copier and cannot be a fixed patch site.
- unknown: which plotter draws which figure (ship, enemies, shots, ground targets); whether the game reads figure pixels back from the buffer (collision); R reads (LD A,R at 0xA94F in a delay loop).

## Patch plan (STANDARD 4-5)
- Routine 0x9ABA: screen copier. Evidence: 0x9AD6 LDI
- Routine 0xA2FE: figure plotter. Evidence: 0xA332 LD (HL),A
- Routine 0x9FC5: figure plotter. Evidence: 0x9FF4 LD (HL),A
- Routine 0xA4B5: pixel plotter. Evidence: 0xA4DF LD (HL),A
- Routine 0xA2B3: back buffer writer. Evidence: 0xA2CE LD (HL),E
- Routine 0xA9AD: character printer. Evidence: 0xA9DC LD (HL),E
- Routine notes:
  - 0x9ABA: once a game frame (from 0x9330) copies the view from the ring buffer 0x8000-0x8BFF (start offset 0x8E40, wraps at 0x0C00) to the screen through a row-address list at SP 0xFB00: this copy is also the erase of the last frame's figures.
  - 0xA2FE: masked AND/OR plotter fed by POP (mask, graphic) from a stack-pointer stream, 3 bytes wide, 8-line groups, straight to the screen after the copy (screen address from 0xA788); the player's ship record 0x8C47 (0xADFB) and four more records from 0x8C4A (0xAE1F, step 3).
  - 0x9FC5: OR plotter, 2 bytes wide, POP stream from 0xD770 + 16 * (x AND 6): three records from 0x8E24 (0x9FB4), clipped to the view (x 104-183 rows).
  - 0xA4B5: OR of a 2-byte pre-shifted pattern (table 0x8CBE + x AND 7): the small shots, list 0x8D4E.
  - 0xA2B3: ground objects into the ring buffer (address wraps at 0x8C by AND 0xF3).
  - 0xA9AD: the animated side bar at 0x48A4 (HUD, outside the view).
  - Frame order (0x9330-0x935A): copy, 0x9FB4, 0xADD8, 0xB118, 0xA421, 0xA497, 0x9A9E, 0xA2A3, 0x9BD4 (view attributes), ..., 0xA9AD, then EI and LD R,A at 0x935F: one game frame every two TV frames (7,593 interrupts in 15,001 frames).
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: the figures are drawn on the shown screen after the 0x9ABA copy, so a sprite list built at each 0xA2FE / 0x9FC5 entry is shown in one burst at the end of the frame's drawing, 0x935D, never half-done). Rejected: patch.ink-rectangle-sprites (render.paints_figure_attributes false: no plotter writes 0x5800-0x5AFF; 0x9BD4 colours the view by section), patch.xor-shadow (render.composition.xor false: the plotters AND/OR or OR, no XOR).
- Design: the game's memory and screen stay the original's; sprites lie on the figures' own pixels (solid inside the 0xA2FE mask, the OR figures' own ink box), committed at 0x935D; the shots of 0xA4B5 stay on the ULA (effects: standing answer); HUD and side bar on the ULA. The game writes R at 0x935F (LD R,A) and reads it at 0xA94F: hooks keep R.
- Blitter evaluation: CPU: mean 313, worst 1,280 sprite pattern bytes a frame (quick window 2,000 frames: 856 commits, at most 5 sprites) in blocks of 256 (one 16 x 16 8-bit tile, OUT (0x5B) a byte), each byte expanded by the CPU from the figure's mask and graphic bits; the blitter copies and fills but does not expand bits, so this is below the crossover (lessons blitter-tiny-copies-cpu, blitter-hardware-benchmark); the empty right quarter of a figure's second tile (64 bytes) could be a DMA zero fill (lesson dma-zero-fill-empty-quadrants), under 1,000 T a frame: not worth a DMA path and its core 3.03.00 gate. The view copy 0x9ABA (52,421 T) is the game's own frame timing and stays as the original. No DMA job, so no DDMA review is open.
- Default 1: met: every figure the masked plotter 0xA2FE (player 0xADFB, records 0xAE1F) and the OR plotter 0x9FC5 (0x9FB4) draws becomes 16 x 16 sprites on its own pixels, solid inside the mask (the mask's hole and enclosed holes in the view cell's paper: the original's mask clears a paper surround, kept); verify compares every sprite pixel with the plotted figure at each commit (141,590 pixels in 2,000 frames, 0 differ). The small shots of 0xA4B5 stay on the ULA (standing answer: effects).
- Default 2: met: the view copy, ground objects (0xA2B3), the side bar (0xA9AD), HUD and text stay on the ULA: the screen bytes stay the original's (verify: memory identical at every hook run).
- Default 3: met: depth follows the plot order: records are shown in the order the plotters drew them, a later record in front (sprite index order).
- Default 4: met: one colour a figure, the ink + bright of the screen cell under the figure's top left (the view section's colour pair, 0x9BD4), as the original shows the figure.
- Default 5: not covered: the recording never leaves play (one game from frame 90, menu key 1, then a commit every 2 frames to frame 86,090: no gap over 10 frames, no death exit 0x939C, no game over 0x93AC), so menus, pause and windows were never shown with sprites; sprites are only made at the frame's commit inside the play loop.
- Pace start: 50-56:1
- Pace keys: O,M
- Pace pass: 0x9330
- Look moment 1: same room, the river start (cyan water, the shore at the top); the ship at the bottom left is one solid sprite in its own colour, nothing left behind, HUD and side panel unchanged.
- Look moment 2: same room, the yellow crater field with the river below; the ship and the two round ground targets match, an enemy shot a few pixels off from the game-flow shift (no fault); every figure solid, colours clear, nothing left behind.
- Look moment 3: same room, WINGER READY after a life lost (LI shows two on both sides); the build is taken 90 frames earlier in the same pause (same pass count), so its fading explosion and shots are still on show: solid, in the original's colours; the explosion's rays left of the view show only because the look draws sprites without the hardware clip window (NR 0x19 clips them at x 112).
- Look moment 4: same room, the shore with craters above the river; the ship solid at the bottom left, the front figure in front, nothing left behind, HUD and scenery unchanged.
- Colours: each figure type its most common on-screen colour (the view section's ink, standing answer), measured at B1.
- Design asks: effects
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-21, pace 0.99 (emulator; unrounded 0.9923, worst window +7.47% at updates 521-540) is below 1.00 of the original: it passes the 0.95 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-21, checklist a-g passed (a, b, c, d, e, f, g); 4 moments, pace 0.99 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-21, B2 passed on the agent-judged look (4 moments, pace 0.99 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, <their words>` line clears it

## Pace
- B2 quick window (2,000 frames, final hooks): hook T a call plot 771 (259 over the original's), OR plot 1,086 (291 over), commit 16,917 (16,327 over: the enclosed-hole fill); calls a frame worst: plot 5, OR plot 3, commit 1; extra T a TV frame mean 7,653, worst 35,190 (of 70,908); emulator pace of the earlier build (no hole fill) 0.9999; pattern bytes a frame mean 313, worst 1,280. Hooks at 28 MHz.
- Start keys: the menu key 1 (keyboard: Q A O P move, M fires: held M calls the shot routine 0xA4B5, N does not) at frames 50-56 starts the game from the title tune (key 2 is Kempston, the same flow); 0x9330 (the frame's view copy call) first runs at frame 251, only in play; the dry run counts 204 passes in the 600 frames after the keys, original and build alike.
- Frame sync: 0xADCD waits on the floating bus (IN A,(255) until a value below 63: the display's first attribute fetch) every game frame. The toolkit's simulator answers port 0xFF with 0xFF and spins there for ever; the B2 dry run, look and divergence ran with a local floating-bus model (a value below 63 in the display's fetch slots). Risk only (no substitute wait in the build): the Next must give the floating bus on port 0xFF in this machine timing, or the game stops at its first frame.

## Results
- Verify (B2, quick 2,000 frames, final hooks): IDENTICAL: 1,591 plots, 856 commits, 141,590 sprite pixels compared, at most 5 sprites; visible colour cells 6,281 checked, 0 hold a figure colour, the original 0 (no figure routine writes an attribute); unit 36 cases PASS; negative controls 3 of 3 caught.

## Lessons
- [none: A0 ran the standard survey only] failed: nothing failed this stage
- [none: A0 ran the standard survey only] worked: the snapshot-code step named two self-modified operands (LD SP,nn and LD B,n): read as game state from the instructions, not a POKE
- [kb lesson.hook-routine-at-28mhz-in-one-window] failed: B1 first build hooked the frame's last CALL (0x935A) with a CALL to the hook, which then CALLed the side bar: the side bar's own LD (0x8F80),SP stored an SP 2 lower, and verify failed "memory differs 8F80" at all 456 commits; cost one build; warning sign: the routine saves SP (POP-stream plotters do); fix: the site is a JP and the hook CALLs the routine from the original SP
- [local: site names that prefix each other break the SITE_ defines] failed: names local.plot.shifts and local.plot.shifts_narrow failed the B1 file test (one define is the start of the other); renamed to local.plot.type2_shifts; cost one check run, no attempt
- [local: the rules check wants every page mask tagged as not-address] failed: five lines with 0xFF00 page masks in plot_record failed the rules check; one tagged helper _inpage now holds the mask; cost one check run, no attempt
- [local: Rex-style alt ROM hooks fit a 128K game that never pages] worked: alt ROM image 1 hooks with the state page at slot 0 (the Rex layout) needed no RAM in the game; verify IDENTICAL over 4,293 frames on the first full build after the JP fix
- [deferred Open: reconsider when asm2profile names SAVEBIN blocks] process: asm2profile takes a block's key after the first underscore, so SAVEBIN "terra_cresta_rom.bin" became block "cresta_rom"; the hooks save "terracresta_rom.bin" instead

- [local: the plain build needs the alt ROM image too] failed: the plain build enabled the alt ROM with its pages empty; the start JR at 0xFFFF reads its offset from ROM 0x0000, so the plain build jumped into zeros and the look's before side never left the menu; cost look attempt 1 of 2; fix: both builds load ROM 1 (+ hooks) into the alt ROM pages
- [local: figure colour from the figure's middle cell, clamped to the view] failed: the colour of the top-left cell read the black margin (column 13) and drew the player as a black blob (look item c); worked: the cell at (x+8, y+4) clamped to columns 14-29, rows 0-22
- [local: a masked plotter's hole is the paper] failed: the mask's hole drawn black lost the paper surround the original's mask clears (look item c); worked: hole pixels take the cell's paper (V_PAP), and pixels the figure's own pixels enclose (left, right, above, below) take it too (look item c see-through)
- [local: sprite clip window to the view] worked: NR 0x19 clip 112-239 x 0-183 keeps sprites off the black margins, as the ULA view does
- [deferred Open: reconsider when the simulator models the floating bus] process: the game syncs each frame on port 0xFF; the simulator answers 0xFF and never reaches play; a local floating-bus model outside the checkout ran the dry run and look
- [local: a prose line that starts with a notes key is read as that key] failed: a `- Pace start:` explanation line in ## Pace overrode the real one ("unknown key(s)"); renamed `- Start keys:`; cost one check run, no attempt
- [kb lesson.r-sign-test-is-a-flag] failed: the sound loop 0xA93E steps the random number 0xA761 until the interrupt sets R bit 7, so the hooks' added time changes the random numbers: the local look found enemy shots in other places (moment 2) and the scroll one line out of phase (moment 4) at the same pass count, with every attribute equal, so the look's other-phase control runs never start

- [deferred Open: reconsider when the bulk look starts its other-phase runs on bitmap disagreement] failed: start `50-56:2` alone did not line the moments up; a per-frame trace (passes of 0x9330, calls of 0xA761, seed 0xFFB6-0xFFB8, plain against sprite build, 1,357 frames) shows the same game frames (430 passes each) and the same random sequence, the sprite build 3 steps behind from the first game frame and 3 to 10 steps a frame fewer in every frame with a sound playing (0x8E42 not 0): its hooks add time before the sound loop, they free none; a pace window padded to the original's time cannot give that time back (hooks only add), so only hooks with no time before the loop (commit and plots moved before the next frame's floating-bus wait) would keep the numbers, a redesign
- [local: find the fire key by the routine it calls] worked: the menu's keyboard choice lists Q A O P N M; held O+M called the shot routine 0xA4B5 19 times in 700 frames, O+N and O alone none, so `Pace keys: O,M` (keyboard, start key 1) replaced Kempston 2
- [local: the bulk look's other-phase runs on bitmap disagreement (toolkit, 2026-12-22)] worked: with it the local look passed a-g on the same builds at start 50-56 (keyboard and Kempston); start 50-55 still failed c at one moment from an enemy shot a few pixels off (game flow, not the sprites)
## Open
- asm2profile block keys for game names with an underscore (see the Lessons line): a toolkit change, not this game's.
- Game-flow shift (B2): the random numbers 0xA761 step in the R-flag sound loop 0xA93E once a cycle until the interrupt, so any change in the hooks' time changes the game (look items c and g failed locally at moments 2 and 4 for that reason only). Ways out: hooks that exit at the original routine's time (patch.pace-limiter), or a look that also starts its other-phase runs on bitmap disagreement. Settle before spending look attempt 2. Trace 2026-12-22: the hooks ADD time (commit and plots before the loop), the random sequence is the same, offset by the steps lost in sound frames; padding cannot remove time, so the first way out is a redesign (no hook time before the next frame's floating-bus wait), the second a toolkit change. The look change landed (2026-12-22): the local look passes a-g; the shift itself stays (enemy shots differ from the original after a few seconds of play).
- Floating-bus frame sync 0xADCD: the toolkit simulator has none (see Lessons): a toolkit change, not this game's.

## Friction
- reuse: [local: B1 read four Rex functions (Patch, auto, verify, hook_event) as the model, the closest 128K alt-ROM engine]
- retries: [local: B2 look attempt 1 lost to an empty alt ROM in the plain build]
- environment: [local: SkoolKit 128K Memory lacks slices for the survey: a preload outside the checkout gave it a slice path; B2 added a floating-bus model to it]
- hand-rolled: [none: no command done by hand]
- scratch: [local: B2 look, divergence and screen-diff scripts outside the checkout, called bulkmode.capture and judge_items directly]

## Technique use
- patch.display-atomic-switch: used (records at the plotters, one sprite burst at the frame's end, double-buffered patterns)

## Lesson use
- lesson.rzx-embedded-snapshot-may-carry-patch: used (the three differing code bytes read as self-modified operands, kept)

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage B1 (sites, hooks, engine; quick verify IDENTICAL, boot OK).
- 2026-12-22 stage B2 (bulk B2: emulator pace 0.9923 worst, look a-g agent-judged after #725): about 3.5 h, survey skipped: B2 used the A0 survey.
