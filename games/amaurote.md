# Amaurote (128K, isometric city hunt in one ink a district)

Techniques: `patch.clean-scenery`, `patch.pace-limiter`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B1 built, 1.0. Open: the whole recording (586,932 frames; compared so far: the first 9,000), the record (docs/records), two emulators.

## Snapshot and start (0b)
128K; the recording's own start state, bank 0 at 0xC000, IM 2, interrupts on. Start-up tail 0xBF1E (dead bytes) in both files: the converter's own choice for the plain one, 0x8B53, is game code (it stopped at the start in JNext); 0x5B00-0x5BFF kept.
- Start keys (free run): `SPACE` at frames 200-210 and 600-610; play from frame 2508.

## Suitability and coverage (stage 0)
Moving figures: yes: the player's walking machine, insects, bombs, supplies on a parachute, up to 50 sparks. No colour clash: a district has one ink on black, so figures get lost in the city; the gain is one fixed colour for each kind.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: plotter 0x88CF writes figures into a buffer of the view at 0x6C00 (128 lines of 28 bytes), 0x82D1 draws the scenery in front over them, 0x8665 a frame of hexagons; 0x98F8 / 0x9966 copy a rectangle for each thing, 0x84C3 the whole view, 0x83C4 dissolves it in; 0x889E puts the kept background back.
- observed: pictures: table 0x8AEA (machine, 7 used), 0x8B02 (12 different insects, 4 bombs, parachute); lines from the lowest up, ink and mask in turn. 24 different pictures, each with its own closed black ring.
- observed: the supply below height 4 is drawn with a bomb's picture: colour follows the thing's record, not the picture.
- observed: the interrupt 0x8044 puts right the two bytes under SP, because the plotter reads pictures with POP.

## Patch plan (STANDARD 4-5)
- Routine 0x88CF: figure plotter. Evidence: 0x89F0 LD (HL),A
- Routine 0x82D1: figure plotter. Evidence: 0x82DC LD (HL),A
- Routine 0x98F8: screen copier. Evidence: 0x9914 LDI
- Routine 0x84C3: screen copier. Evidence: 0x84DF LDI
- Routine 0x889E: erase. Evidence: 0x88B4 LDI
- Routine 0xB412: pixel plotter. Evidence: 0xB4EB LD (HL),A
- Chosen: patch.clean-scenery (the plotter's column switches, 0x8AB8 and 0x8AD6, say NOP: it keeps the background as before and draws nothing, so buffer and screen hold the bare scenery); patch.pace-limiter; patch.preserve-r (R is read at 0x914E and 0xB2F0); patch.restore-speed.
- Hooks: 0x89CB / 0x89E2 a figure's lines, 0x82D1 / 0x82F9 a piece of scenery in front (both loops run at 28 MHz), 0x88A3 a figure taken out, 0xA8CB a pass, 0x84C6 / 0x84CD the whole view, 0x83F6 a dissolve, 0x845D / 0x846B the buffer emptied or filled, 0xB4EB / 0xB471 / 0xB49B sparks, 0x8061 / 0x8071 the handler. The two rectangle copiers need no hook: figures change together as a pass begins its copies.
- Interrupts: they stay on in every hook; the handler gets the ROM in slots 0 and 1 and the game's speed first, our pages come back at its end (its music writes port 0x7FFD, which takes them out). Its two calls stand in 0xBF1E-0xBF5F, put there by the first hook, because the start-up code runs in the same bytes.
- Stack: at 0x89CB and 0x82D1 SP reads data: no stack, no CALL there; everywhere else the hooks use their own stack and at most 8 bytes under the game's.
- Sprites: four patterns for each figure, made anew every pass, two halves of 60 in turn: 15 figures, as many as the game's list holds. Eight patterns for sparks. Most at once in the frames compared: 66.
- What stands in front: the pieces drawn after a figure, the frame of hexagons and the view's edge are taken out dot by dot; every other dot of the outline shows, black as the original clears it.
- When a figure shows: a thing that has just appeared can get a screen rectangle made from where its record's last thing stood (0x98CA, 0x99B0): empty or elsewhere, and the screen shows the figure only a pass later. The rule: the screen shows a figure only in the cells some thing's rectangle covers in this pass, so `copied` does the game's sums (`rect`): a figure whole inside its own rectangle is left alone; else all the rectangles count and the cells none covers are hidden. A thing that is gone still copies the place where it stood.
- A piece of scenery in front hides only in the columns the game stores: its loop leaves out (NOP for LD (HL),A) those the figure of the moment does not touch, so an earlier figure keeps its dots there. `h_front` notes the four stores with the piece.
- Interrupts: the handler's way in always pages the ROM back: a test of v_s1 left our page in when the interrupt fell between the note and the NEXTREG.
- See-through effect: no: masks; the parachute's hole and the gaps between legs stay open.
- Player colour: chosen ink 7, bright 1: the machine is drawn white-bodied and has no colour of its own (it takes the district's ink). Scenery beside it over the whole recording: white 26 %, yellow 22 %, bright cyan 19 %, the rest green and others. Dark white is hard to see in 24 % of the pictures looked at, bright white in 3 %.
- Other colours: insects dark red and supplies dark magenta (no district has them), bombs and sparks bright white; a spark that clears dots is black.
- Player figure: not told: pictures by frame are still to be made for the sheet
- Figure outline: mask: 1 pixel, 4 neighbours, black: the ring the game's own pictures have and the paper of every district; the masks' dots beyond it (at most 9 a picture) go with it, as the original clears them.
- Clean scenery: possible: it is what buffer and screen hold in this build.
- New feature: every kind of figure has its own fixed colour
- Pace: hooks and their waits take 1.003 of the replaced code's time in the first 9,000 frames (simulator); time won by the fast loops pays for making the pictures, the rest is waited out.
- Blitter evaluation: not used because making the patterns, not moving them, takes the time (docs/DDMA.md).

## Lessons
- [local: at B1 hooks; cost not measured; interrupts] failed: a first version held interrupts off in every hook and asked the video line before long work: 60 short hooks a pass would still have lost about one interrupt in three passes (worked out, not measured).
- [local: outline; cut figures] failed: leaving off outline dots with no body dot beside them on show: the game's mask clears them, and an earlier figure showed through.
- [local: screen rectangles] failed: showing every figure of the buffer at a pass: the game does not copy a new thing's figure at once.
- [local: scenery in front; columns] failed: taking a piece as four columns wide: the game's loop had some of its stores switched off, and an earlier figure lost up to 42 dots (10 screens in 35,793). Read a loop's patched instructions, not only its data.
- [local: screen rectangles; whole or not at all] failed: showing or hiding a figure whole: a new thing's rectangle can cover its upper lines only (frame 79614). Cells are the unit.
- [local: unit cases; the game's copier] worked: the original's copy routine, run on a buffer full of ink, tells which cells a pass renews: a truth for made-up things without writing the sums twice.
- [local: interrupt tests; one spacing] failed: unit cases with an interrupt every 37 instructions passed with a race in the paging; other spacings hit it.
- [local: free bytes] worked: the start-up tail's bytes can hold run-time code if the first hook, not the loader, puts it there.
- [local: plotter] worked: a plotter that switches its columns by patching LD (HL),A to NOP needs no hook to stop drawing: make its table say NOP; time and R stay.

## Friction
- reuse: [none: nothing shared was missing]
- retries: [local: at tools/asm2profile.py; cost 2 attempts; a global label ends the scope of the assembler's local ones]
- environment: [none: nothing]
- hand-rolled: [none: nothing]
- scratch: [none: dropped]

## Technique use
- [none: the cards' ideas were used from the design, none was read this stage]

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-28 B1: built from the checked design; first 9,000 frames identical, unit cases (made-up crowds, sparks, interrupts inside the hooks) and 11 planted faults.
- 2026-12-28 B1, whole run: figures shown by the cells the game copies, scenery hiding only in the columns it stores, the interrupt race; unit cases with interrupts at four spacings, 82 made-up rectangles, 14 planted faults. Hooks' model to frame 111,000: 36,014 screens identical, time 0.999 of the original's.
