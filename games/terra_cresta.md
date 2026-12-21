# Terra Cresta (128K, vertical scrolling shoot-em-up, Imagine 1986)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: terra_cresta.z80 sha256 a0306f0bbfad, terra_cresta.rzx sha256 0b13cf38c81d, 15001 of 86092 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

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
- Blitter evaluation: not used because the view copy 0x9ABA is the game's own frame timing (52,421 T) and stays as the original; the figures are 2-3 bytes wide (docs/DDMA.md).
- Colours: each figure type its most common on-screen colour (the view section's ink, standing answer), measured at B1.
- Design asks: effects
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"

## Lessons
- [none: A0 ran the standard survey only] failed: nothing failed this stage
- [none: A0 ran the standard survey only] worked: the snapshot-code step named two self-modified operands (LD SP,nn and LD B,n): read as game state from the instructions, not a POKE

## Friction
- reuse: [none: first look at this engine]
- retries: [none: no attempt lost]
- environment: [local: SkoolKit 128K Memory lacks slices for the survey: a preload outside the checkout gave it a slice path]
- hand-rolled: [none: no command done by hand]
- scratch: [none: no scratch scripts]

## Technique use
- [none: A0 survey only]

## Lesson use
- lesson.rzx-embedded-snapshot-may-carry-patch: used (the three differing code bytes read as self-modified operands, kept)

## Stage log
- 2026-12-21 stage 0 (intake: survey, gate, notes).
