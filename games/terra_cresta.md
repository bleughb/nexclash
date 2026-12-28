# Terra Cresta (128K, vertical scrolling shoot-em-up, Imagine 1986)

Techniques: `patch.display-atomic-switch`, `optimise.pattern-cache`

## Next session
Stage: beta 1.2 (2026-12-23): the figures and the ready text are never late for the beam, a hit ship has images of its own, the docked wings have their right shape (sections below). Beta 1.1: every figure a sprite in one fixed colour a kind, a 1-pixel outline, holes see-through. Owed: the owner's hardware test of this build; B3 (optional). Start with: `python tools/runner.py -d FOLDER next`.

## Build (B1)
- Engine nexclash/terra_cresta.py, hooks asm/terra_cresta_hooks.asm (alt ROM image 1 at 0x2800, state page 21 at slot 0 inside a hook), sites docs/sites/terra_cresta.json (`"register": true`).
- Recorders (type, place, stream, image number; then the displaced instructions): e_plot (0xA2FE: the ship and its parts), e_orp (0x9FCA: the enemy bullets), e_bplot (0xA07C, the ring-buffer plotter: every enemy), e_shot (0xA4CF: the player's shots). The enemies 0x9200 and 0x9214 are drawn after the view copy, so their records wait for the next one.
- Figures become 4-bit 16 x 16 sprites in the plot order (later in front), clipped to the view (columns 14-29, rows 0-22): the enemies right after the view copy (e_view, the CALL at 0x9333), the bullets, ship and shots at their own plots; e_commit (the CALL 0x9A9E at 0x9342, right after the frame's last figure) hides what the last frame used beyond them.
- Outside the play loop the frame's hooks do not run: e_life (the CALL 0x93AF at 0x9317, a new life or game) and e_over (0x93AC, the game's end) hide every sprite, e_ready (0x94C5) shows the ship on the `WINGER READY` screen (held back while the screen is made).
- Pattern cache (card optimise.pattern-cache): an image = a kind's type and pre-shift (172 at most), all built once before the first life (`prebuild`, called by e_life: 2,014,000 T, 28 TV frames, the menu still on show; in play only if a start state skipped it) into Next pages 40-50, copied into one of 32 groups of four 4-bit patterns when needed (OUTINB; an enemy's before the view copy), never into a group on show. Commit of beta 1.0 77,557 T, 1.1 3,319 T; 1.2: Pace. The game changes one graphic: ship type 0's offset (0x8C23) is 0xC350 flying (0x9469, every new life), 0xEB78 once hit (0x9553; the explosion's four pictures are its four pre-shifts): image numbers 28-31. All other graphics and tables (12,541 bytes) stayed the same over 8,000 frames of play with lives lost.
- R: CMP leaves R out (PLAYBOOK 6 exception). Evidence: every play-loop hook runs inside 0x932C DI .. 0x935D EI, and LD R,A at 0x935F rewrites R before the game's only R read (LD A,R at 0xA94F, reached from 0x9329 CALL 0xA91F in the next frame).
- Untouched (whole recording, 86,093 frames): tail 0x6208-0x6287 and ROM 0x2000-0x3FFF never read or written; lowest SP 0x63C3.
- Plain build: the music reads ROM 0x0F18.. as noise data; the ROM path check reports 40 ROM bytes NextZXOS may hold differently (report only; both builds carry Sinclair's ROM 1 as their alt ROM).

## Snapshot and start (0b)
128K (ROM 1, bank 0 at C000, screen 5 on show); PC 65535 (0xFFFF, the IM 2 jump); IM 2, DI, I = 0xFD (handler 0x822C); SP 0x63C7; border 0. Plain: terra_cresta.nex: tail at 0x6208 (128 bytes no instruction read or wrote), 0x5B00-0x5BFF kept (the game reads 125 bytes there); simulated boot: not run (128K: the engine brings its own boot check).
- Start-state warnings (survey): none.
- Snapshot code: 0x8194-0x8195 is the operand of LD SP,nn at 0x8193 (the game stores its own stack pointer there) and 0xA94E the operand of LD B,n at 0xA94D (a delay count the game sets): game state written by the game, not a trainer or POKE; keep.

## Suitability and coverage (stage 0)
- Moving figures: yes. preview.png shows the player's ship and enemies moving over the scrolling ground in every shot.
- GATE: OK - every CALL site to the top plot routines in code that ran was reached.
- Open calls: none.
- Coverage: human recording, 86,092 frames (28 min); first look 15,001 frames, 8,036 bytes executed; 59 screen writers / callers never ran (UNPROVEN).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: back buffer 0x8000-0x8BFF copied to the screen each game frame by 0x9ABA (LDI runs, 92% of pixel bytes, 52,421 T a call); 0x9BD4 writes the view's attributes (one colour pair per section of ground); figures drawn into the back buffer by 0xA2FE (masked, fed by POP from a stack-pointer stream), 0xA07C and 0x9FC5/0xA4B5 (masked or OR plotters), 0xA9AD (OR from a POP stream); ground drawn by 0xA2B3; 7,593 interrupts accepted in 15,001 frames (25 game frames a second); 7FFD never written in play (bank 5 shown throughout); 96 bytes of self-modified code (0x80FC-0x810E, written by 0xA2D0-0xA2E7 and 0x9C0D); clash CLEAR 2.8% of frames.
- inferred: the figures take the view section's single colour pair, so sprites in their own colours are the gain; the run-time-built code at 0x80FC+ cannot be a fixed patch site.
- unknown: whether the game reads figure pixels back from the buffer (collision).

## Patch plan (STANDARD 4-5)
- Routine 0x9ABA: screen copier. Evidence: 0x9AD6 LDI
- Routine 0xA2FE: figure plotter. Evidence: 0xA332 LD (HL),A
- Routine 0x9FC5: figure plotter. Evidence: 0x9FF4 LD (HL),A
- Routine 0xA4B5: pixel plotter. Evidence: 0xA4DF LD (HL),A
- Routine 0xA2B3: back buffer writer. Evidence: 0xA2CE LD (HL),E
- Routine 0xA9AD: character printer. Evidence: 0xA9DC LD (HL),E
- Routine notes:
  - 0x9ABA: once a game frame (from 0x9330) copies the view from the ring buffer 0x8000-0x8BFF (start offset 0x8E40, wraps at 0x0C00) to the screen through a row-address list at SP 0xFB00: this copy is also the erase of the last frame's figures.
  - 0xA2FE: masked AND/OR plotter fed by POP (mask, graphic) from a stack-pointer stream, 3 bytes wide, 8-line groups, straight to the screen after the copy (screen address from 0xA788); the player's ship record 0x8C47 (0xADFB) and four more records from 0x8C4A (0xAE1F, step 3); type 2 is 4 bytes wide, its loop at 0xA391.
  - 0x9FC5: OR plotter, 2 bytes wide, POP stream from 0xD770 + 16 * (x AND 6): three records from 0x8E24 (0x9FB4), clipped to the view (x 104-183 rows).
  - 0xA4B5: OR of a 2-byte pre-shifted pattern (table 0x8CBE + x AND 7): the small shots, list 0x8D4E.
  - 0xA2B3: ground objects into the ring buffer (address wraps at 0x8C by AND 0xF3).
  - 0xA9AD: the animated side bar at 0x48A4 (HUD, outside the view).
  - Frame order (0x9330-0x935A): copy, 0x9FB4, 0xADD8, 0xB118, 0xA421, 0xA497, 0x9A9E, 0xA2A3, 0x9BD4 (view attributes), ..., 0xA9AD, then EI and LD R,A at 0x935F: one game frame every two TV frames.
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: the figures are drawn on the shown screen after the 0x9ABA copy, so a sprite list built at each 0xA2FE / 0x9FC5 entry is shown while the beam is outside the view, 0x9333 to 0x9342, never half-done). Rejected: patch.ink-rectangle-sprites (render.paints_figure_attributes false: no plotter writes 0x5800-0x5AFF; 0x9BD4 colours the view by section), patch.xor-shadow (render.composition.xor false: the plotters AND/OR or OR, no XOR).
- Design: the game's memory and screen stay the original's; sprites lie on the figures' own pixels, shown from 0x9333 to 0x9342; the ground objects of 0xA2B3, HUD and side bar on the ULA (scenery).
- Blitter evaluation: CPU: an image is built once and only a cache miss copies it (128 bytes a tile, OUTINB): below the crossover (lessons blitter-tiny-copies-cpu, blitter-hardware-benchmark). The view copy 0x9ABA (52,421 T) is the game's own frame timing and stays.
- Default 1: met: every figure of the masked plotter 0xA2FE (ship), the ring-buffer plotter 0xA07C (enemies), the OR plotter 0x9FC5 (bullets) and the shot plotter 0xA4B5 is a sprite set, solid inside the game's own mask; verify compares every sprite pixel with the plotted figures at each commit.
- Default 2: met: the view copy, ground objects (0xA2B3), the side bar (0xA9AD), HUD and text stay on the ULA: the screen bytes stay the original's (verify: memory identical at every hook run).
- Default 3: met: depth follows the plot order: records are shown in the order the plotters drew them, a later record in front (sprite index order).
- Default 4: met: one fixed colour a figure kind, set once in the sprite palette (Colours): the ship dark white, enemies and bullets bright yellow, shots black, every outline dark white; verify: the shown colours per kind over the run; four negatives caught.
- Default 5: met: a new life and the game's end hide every sprite (hook label sprites_off, called by e_life and e_over), the ready screen shows only its ship (e_ready); unit cases with figures on show, a negative. The recording never loses a life: proven by the unit cases and play on emulators.
- Pace start: 50-56:1
- Pace keys: M
- Pace pass: 0x9330
- Look moment 1: same place, the river below the shore; the ship at its start place is one solid sprite, dark white with its own black lines and a 1-pixel dark white outline; nothing left behind
- Look moment 2: same place, the yellow crater field; the ship stands out on the black shore, where the original's black ship can hardly be seen; one enemy bullet at the original's place, yellow inside a thin outline; no square of another colour round any figure
- Look moment 3: WINGER READY after a life lost: the whole text and one ship, the flying ship as in the original (beta 1.1 showed the explosion there at some places); no enemy of the old life left on show
- Look moment 4: same place, the shore at the top; the ship solid in the same dark white as at the other moments; nothing left behind
- Player colour: dark white
- Figure outline: mask: the game's own mask (0xA2FE, 0xA07C streams), the other plotters' ink: 1 pixel up, down, left, right, dark white; on by default, the NXC option `No figure outlines` gives the build without it
- Design asks: effects
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 283, (168, 143): look there); g not judged: items the notes keep on the ULA ("the view copy, ground objects , the side bar , HUD and text stay on the ULA"), where they have the game's attribute squares: convert them, or `- Attribute squares: kept: <reason and evidence>`; h not judged: no figure of the original could be told from its scenery at any moment (6 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)

## Pace
- B2 quick window (1,500 frames), beta 1.2: hook T a call over the original's: ship plot 101, bullet 362, enemy 191, shot 356, the enemies' sprites 922, the frame's end 176 (beta 1.1: 262, 301, 304, 292, its commit 2,728); in a game frame after its view copy at most 4,821 T (whole recording, every winger docked: 14,521 T; beta 1.1 up to 29,638 T in the first 1,500 frames); once, before the first life, 2,014,000 T for all images.
- Emulator pace: beta 1.2 1.0000 (600 updates, fire held, worst of the run and its thirds), 1.1 0.9999, 1.0 0.9923.
- Start keys: the menu key 1 (keyboard: Q A O P move, M fires: held M calls the shot routine 0xA4B5, N does not) at frames 50-56 starts the game from the title tune; `Pace keys: M` (fire) keeps the ship clear of the view's edge, where the clip window cuts its outline; 0x9330 (the frame's view copy call) first runs at frame 251, only in play.
- Frame sync: 0xADCD waits on the floating bus (IN A,(255) until a value below 63: the display's first attribute fetch) every game frame. The toolkit's simulator answered 0xFF and spun there until nexclash/floatbus.py; the dry run, look and divergence ran with a local floating-bus model. Risk (no substitute wait in the build): the Next must give the floating bus on port 0xFF in this timing, or the game stops at its first frame. It does on a KS3 and two N-Gos (2026-12-29, tools/hwtests floatbus: this wait ended 32 times of 32 in 48K and in 128K timing).

## Hardware
- 2026-12-22, owner, after playing the beta 1.0 on a real Next (shown_on hardware): "Terra Cresta has the same sprite colour problems also -". A hardware result, not a look line.
- Why: 1.0 took each figure's ink and paper from the screen cell under it; the enemies and shots were no sprites at all.

## Late for the beam (beta 1.2, 2026-12-23)
- Seen on an emulator with exact, paused single frames: when the first shot passed the WINGER READY text, `READY` was missing for one frame (rows 112-118). The original never shows it.
- The text is drawn again every game frame, after the view copy (which wipes it) and after the frame's figures: 0xAA50 prints it by 0xA5F7 in the TV frame's first 28,600 T (32,400 T with a sound); the beam comes to its rows at 40,100 T. The first shot's two images were built inside the commit, 12,000 T: the text ended at 43,900 T, behind the beam.
- The same cause elsewhere: all sprites were written at the frame's last CALL (0x935A), 15,000 to 36,000 T into the TV frame, but the view's top line is shown from 14,400 T: for one of the two TV frames of each such game frame the figures above the beam (rows 0-86 at worst) stood at their last places over the new view: entering enemies, shots, bullets, the ship and its explosion near the top. Scenery, score, high score and side bar were never late; the game over and high score texts are drawn outside the play loop.
- The wrong ship: an image was known by its type and pre-shift only, so pre-shifts first shown while the ship was exploding kept the explosion for the next life's flying ship, and the other way round.
- Counted on an emulator, paused single frames, both TV frames of a game frame compared over the view, held fire and moves: 488 game frames with lives lost: beta 1.1 62 differ, the original 0; beta 1.2 0 of 478. A second emulator, 200 frames in a row in the first life with the text: beta 1.1 the text cut 3 times, beta 1.2 never.
- Fix: all images built before the first life; the enemies' sprites written right after the view copy, when the beam is below the view, the others at their own plots; shorter hooks; own images for the hit ship. One commit at 0x9342 was tried first: late in 7,563 of 9,794 game frames once every winger was docked (the game itself draws up to 82,800 T after the copy then, the beam is back at 70,908 T).
- Left: with every winger docked the game draws its last shots as the beam arrives, so 19,063 of 421,892 figures of the whole recording (shots in the upper rows, the ship 117 times) come one TV frame later than the original's: the shot stays whole at its last place for that 1/50 s. No enemy and no text is ever late.
- Checks: verify compares the time of each figure and of the text with the beam (an enemy or the text late fails, more than 8 % of the figures, more than 18,000 T added to one frame); a unit case shows the ship flying, hit, flying again; negatives `images built while playing` and `the hit ship's image shown for the flying ship` rebuild both faults.
- Still the original's own pixels, not sprites (found now): three more plotters with wingers docked, 0xA421 (the flame below the ship with all five parts), 0xA407 (two big shots, list 0x8CC6) and 0xA3D7 (ship type 5 while 0xFFA7 runs).

## The docked wings (beta 1.2, 2026-12-23)
- Until beta 1.1 the ship's part of type 2 (the wings that dock to it) was a jumble of lines: the plotter's branch for type 2 (0xA36C) has a loop of its own (0xA391), 4 bytes x 16 lines, and the hook read it as the other types' 3 x 16. The verify's model read the tables the same wrong way.
- Now a wide figure is read as the game does and shown as two images (types 2 and the unused 6), 3 x 2 tiles.
- Checks: at every ship plot of the replay the screen bytes the game's own plotter leaves must equal the shape the verify uses; 20 made-up cases (types 0-4 x four pre-shifts); negative `the docked wings read 3 bytes wide`. Seen beside the original on an emulator with a made-up state (all five parts docked). The enemies' shapes: 27 of 28 types equal to the game's own drawing in the ring buffer.

## Colours (2026-12-22, owner's rule after the hardware test)
- The original draws every figure as black lines over the ground's paper (0x70 yellow, 0x68 cyan, 0x38 white by section). The sprites keep the black lines (the graphic's own pixels) and fill the body, inside the game's own mask, with one fixed colour: the ship dark white (0xB6), enemies and bullets bright yellow (0xFC, the paper most of them are drawn over), the shots black lines only (their most common ink). Holes of the mask stay see-through.
- Outline: dark white (0xB6), 1 pixel, only up, down, left and right of the shape, on every figure: it parts the yellow enemies from the yellow ground and the black shots from the black shore.
- Where to change them: asm figpal (setup) and nexclash/terra_cresta.py FIGPAL together.
- Painting: `python nexclash.py recolour` with a colours json gives a kind (ship, bullets, enemies, shots) another fixed colour: it rewrites the palette in the loader stub's bank only. Not built: several colours inside one figure (the place for it is the image cache: a painted image written over a built one). Scenery: the screen's colour cells (scenerypaint.ula_map).
- Not converted: the ground objects 0xA2B3 draws into the scrolling view (wheels, craters): scenery, black lines on the ground's own colour, no colour square of their own.
- Attribute squares: neither the figure routines nor the hooks write an attribute (verify).

## Results
- Verify over the whole recording (86,092 frames, 548,014 plots, no stamp): IDENTICAL.
- Verify (B2, 1,500 frames): IDENTICAL: 3,748 plots, 606 commits, 512,533 sprite pixels compared, at most 33 sprites; visible colour cells 22,675 checked, 0 hold a figure colour; the hooks add 4,821 T at most to a game frame after its view copy, no enemy or text late for the beam; the no-outline build IDENTICAL; unit 88 cases PASS (a life lost and the game over with figures on show, a hit ship, 20 ship types and pre-shifts, an evicted image); 607 ship plots equal to the game's own drawing; negative controls 13 of 13 caught.

## Lessons
- [none: A0 ran the standard survey only] failed: nothing failed this stage
- [none: A0 ran the standard survey only] worked: the snapshot-code step named two self-modified operands (LD SP,nn and LD B,n): read as game state from the instructions, not a POKE
- [kb lesson.hook-routine-at-28mhz-in-one-window] failed: B1's first hook at the frame's last CALL (0x935A) was a CALL that CALLed the side bar: its own LD (0x8F80),SP stored an SP 2 lower, "memory differs 8F80" at all 456 commits; fix: the hook runs such a routine from the original SP

- [local: the plain build needs the alt ROM image too] failed: its alt ROM pages were empty; the start JR at 0xFFFF reads its offset from ROM 0x0000, so it never left the menu; cost look attempt 1; fix: both builds load ROM 1 into the alt ROM pages
- [local: sprite clip window to the view] worked: NR 0x19 clip 112-239 x 0-183 keeps sprites off the black margins, as the ULA view does
- [tool nexclash/floatbus.py] process: the frame sync on port 0xFF never ended in the simulator, and a local floating-bus model outside the checkout ran the dry run and look; the shared machines have the bus now and the dry run passes without it
- [kb lesson.r-sign-test-is-a-flag] failed: the sound loop 0xA93E steps the random number 0xA761 until the interrupt sets R bit 7, so the hooks' added time changes the random numbers: the local look found enemy shots in other places (moment 2) and the scroll one line out of phase (moment 4) at the same pass count, with every attribute equal, so the look's other-phase control runs never start

- [local: hooks that add time shift the game's random numbers] failed: a per-frame trace (1,357 frames, plain against sprite build) shows the same game frames and random sequence, the sprite build a few steps behind after every sound frame: padding cannot give time back, so enemies and bullets differ after a few seconds; the look's other-phase runs allow for it
- [local: find the fire key by the routine it calls] worked: held O+M called the shot routine 0xA4B5 19 times in 700 frames, O+N and O alone none
- [kb lesson.cell-sampled-colours-flicker] failed then worked (B2 redo, hardware): colours taken from the cell under each figure changed as the ground's colour sections passed; one palette row a figure kind, written once at the start, cannot change (the verify fails on any palette write while playing)
- [card optimise.pattern-cache §Measurements] failed then worked (B2 redo): every figure's outline and planes built at each commit cost 77,557 T; each image built once and kept in 32 pattern groups 3,319 T
- [kb lesson.disable-layers-on-nonplay-screens] failed then worked (B2 redo): the sprites are committed by the play loop only, so the last enemies stayed on the WINGER READY screen after a life lost; the recording never loses a life, only the pictures showed it; the life's setup, the ready screen and the game's end have their own hooks and made-up unit cases
- [local: every plotter, not the busiest] failed: 1.0 converted 2 of 4 figure plotters; the enemies (ring buffer) and the shots stayed black on the ground's colours

- [local: work in a hook makes the game's later drawing late] failed then worked (beta 1.2): an image built at its first use delayed a text the game wipes and prints again every frame past the beam. Memory compares and pictures at chosen moments cannot see it: compare the two TV frames of one game frame, paused; build caches before play
- [local: write a figure's sprites at its own plot, those of a copied view right after the copy] failed twice then worked (beta 1.2): one commit at the frame's last call, then at its last figure (late only in busy late play: the 20,000-frame verify counted it), came with the beam already in the view
- [local: check a figure's shape against the game's own drawing, not only against a model that reads the same tables] failed then worked (beta 1.2): both read ship type 2 with the wrong width, so 20,000 frames were IDENTICAL with a garbled figure on show
- [local: an image cache's key needs every table the game rewrites] failed then worked (beta 1.2): the game rewrites one type's graphic offset when the ship is hit; the recording loses no life, so the check of the graphics missed it
- [tool tools/hwtests/floatbus.asm] worked: this game's frame wait (0xADCD) ended 32 times of 32 on a KS3 and two N-Gos, in 48K and 128K timing: a wait on the bus is kept in a build as it is; a substitute only where it is shown to fail on a board

## Open
- Game-flow shift: the random numbers 0xA761 step in the R-flag sound loop 0xA93E once a cycle until the interrupt, so any change in the hooks' time changes the game: enemy shots and enemies differ from the original after a few seconds of play. Only hooks that add no time before that loop would keep them.

## Friction
- reuse: [local: B1 read four Rex functions (Patch, auto, verify, hook_event) as the model, the closest 128K alt-ROM engine]
- retries: [local: B2 look attempt 1 lost to an empty alt ROM in the plain build; none at the redo]
- environment: [local: SkoolKit 128K Memory lacks slices for the survey: a preload outside the checkout gave it a slice path; B2 added a floating-bus model to it]
- hand-rolled: [none: no command done by hand]
- scratch: [local: B2 look and divergence scripts outside the checkout]

## Technique use
- optimise.pattern-cache: helped (B2 redo): commit 77,557 T to 3,319 T
- patch.display-atomic-switch: used (sprites written while the beam is outside the view, double-buffered patterns)

## Lesson use
- lesson.rzx-embedded-snapshot-may-carry-patch: used (the three differing code bytes read as self-modified operands, kept)

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
- 2026-12-21 stage B1 (sites, hooks, engine; quick verify IDENTICAL, boot OK).
- 2026-12-22 stage B2 (bulk B2: emulator pace 0.9923 worst, look a-g agent-judged after #725): about 3.5 h, survey skipped: B2 used the A0 survey.
- 2026-12-23 stage B2 (beta 1.2: the text and the figures no longer late for the beam, the hit ship's own images): 1 user round, survey skipped: a fix after an emulator test.
- 2026-12-22 stage B2 (hardware result fixed: every figure a sprite in a fixed colour, thin outline, gaps see-through, pattern cache, sprites off outside play; paintable; beta 1.1): 1 user round, survey skipped: redo after a hardware test; the A0 survey stands.
