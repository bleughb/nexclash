# Amaurote (128K, isometric city hunt in one ink a district)

Techniques: `patch.clean-scenery`, `patch.pace-limiter`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: B2 passed, beta 1.0; 1.1 (pictures made at start-up) built, its whole verify owed. Next: a test on a board. A1, B1 and B2 passed; whole recording verified as a sample; pictures looked at on JNext and OverSpec.

1.1: the sprite pictures are made from the game at start-up. Play code as 1.0 (builds compared byte for byte: only the picture maker, its recipe, the picture banks and the start differ); the speed figure was measured on 1.0.

## Snapshot and start (0b)
128K; the recording's own start state, bank 0 at 0xC000, IM 2, interrupts on. Start-up tail 0xBF1E (dead bytes) in both files: the converter's own choice for the plain one, 0x8B53, is game code (it stopped at the start in JNext); 0x5B00-0x5BFF kept.
- Start keys (free run): `SPACE` at frames 200-210 and 600-610; play from frame 2508.
- ROM bytes: two noise routines use the ROM as a table of random clicks, and nothing else does. Bank 6 `0xC0BB LD A,(BC)` (loop 0xC0B7-0xC0C9): the byte steps the address C, then with R gives bit 4 of port 0xFE (`0xC0C4 OUT (0xFE),A`). Bank 4 `0xCD39 LD A,(BC)` (0xCD37-0xCD48): bit 4 of the byte goes to the speaker. No random number of play and nothing in memory comes from them (R is read on its own); A is loaded anew after. On the Next's ROM 614 of the 625 bytes read differ (frames 1231 on), so these noises sound a little different in both builds; timing is the same.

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
- Routine 0xB412: pixel plotter. Evidence: 0xB4EB LD (HL),A
- Routine 0x82D1: back buffer writer. Evidence: 0x82DC LD (HL),A
- Routine 0x8665: back buffer writer. Evidence: 0x867A LD (HL),A
- Routine 0x889E: erase. Evidence: 0x88B4 LDI
- Routine 0x98F8: screen copier. Evidence: 0x9914 LDI
- Routine 0x84C3: screen copier. Evidence: 0x84DF LDI
- Routine 0x83F6: screen copier. Evidence: 0x841A LD (HL),A
- Routine 0x85B7: attribute writer. Evidence: 0x85CC PUSH DE
- Routine 0xAF70: scroller. Evidence: 0xB03A LD (HL),A
- Chosen: patch.clean-scenery (the plotter's column switches, 0x8AB8 and 0x8AD6, say NOP: it keeps the background as before and draws nothing, so buffer and screen hold the bare scenery); patch.pace-limiter; patch.preserve-r (R is read at 0x914E and 0xB2F0); patch.restore-speed.
- Hooks: 0x89CB / 0x89E2 a figure's lines, 0x82D1 / 0x82F9 a piece of scenery in front (both loops run at 28 MHz), 0x88A3 a figure taken out, 0xA8CB a pass, 0x84C6 / 0x84CD the whole view, 0x83F6 a dissolve, 0x845D / 0x846B the buffer emptied or filled, 0xB4EB / 0xB471 / 0xB49B sparks, 0x8061 / 0x8071 the handler. The two rectangle copiers need no hook: figures change together as a pass begins its copies.
- Interrupts: they stay on in every hook; the handler gets the ROM in slots 0 and 1 and the game's speed first, our pages come back at its end (its music writes port 0x7FFD, which takes them out). Its two calls stand in 0xBF1E-0xBF5F, put there by the first hook, because the start-up code runs in the same bytes.
- Stack: at 0x89CB and 0x82D1 SP reads data: no stack, no CALL there; everywhere else the hooks use their own stack and at most 8 bytes under the game's.
- Sprites: four patterns for each figure, made anew every pass, two halves of 60 in turn: 15 figures, as many as the game's list holds. Eight patterns for sparks. Most at once in the frames compared: 66.
- What stands in front: the pieces drawn after a figure, the frame of hexagons and the view's edge are taken out dot by dot; every other dot of the outline shows, black as the original clears it.
- When a figure shows: a thing that has just appeared can get a screen rectangle made from where its record's last thing stood (0x98CA, 0x99B0): empty or elsewhere, and the screen shows the figure only a pass later. The rule: the screen shows a figure only in the cells some thing's rectangle covers in this pass, so `copied` does the game's sums (`rect`): a figure whole inside its own rectangle is left alone; else all the rectangles count and the cells none covers are hidden. A thing that is gone still copies the place where it stood.
- A piece of scenery in front hides only in the columns the game stores: its loop leaves out (NOP for LD (HL),A) those the figure of the moment does not touch, so an earlier figure keeps its dots there. `h_front` notes the four stores with the piece.
- Interrupts: the handler's way in always pages the ROM back: a test of v_s1 left our page in when the interrupt fell between the note and the NEXTREG.
- See-through effect: no: every picture has its mask (the plotter 0x88CF ands the mask, then ors the ink: 0x89F0 LD (HL),A); the parachute's hole and the gaps between legs stay open.
- Replaced loop: 0x84CD-0x84D0: a wait alone (DJNZ to itself behind LD B,0): the hook spends its time less its own work, leaves B = 0 and goes on at 0x84D1, never back into it.
- Player colour: chosen ink 7, bright 1: the brief of this build (not the owner), 2026-12-28, "bright white, measured clear against the scenery": the machine is drawn white-bodied and has no colour of its own (it takes the district's ink). Scenery beside it over the whole recording: white 26 %, yellow 22 %, bright cyan 19 %, the rest green and others. Dark white is hard to see in 24 % of the pictures looked at, bright white in 3 %.
- Other colours: insects dark red and supplies dark magenta (no district has them), bombs and sparks bright white; a spark that clears dots is black.
- Player figure: frame 6856, 163,90-188,119: the walking machine on open ground, seen in the picture of that frame of the recording (its pictures: table 0x8AEA).
- Figure outline: mask: 1 pixel, 4 neighbours, black: the ring the game's own pictures have and the paper of every district; the masks' dots beyond it (at most 9 a picture) go with it, as the original clears them.
- Clean scenery: possible: it is what buffer and screen hold in this build.
- Design asks: effects, outlines, items, colour none
- Masks: the pictures' own mask planes
- Figure colours: one fixed colour a kind (machine, bombs, sparks bright white; insects dark red; supplies dark magenta), by the thing's record; body, inside and outline are palette entries of their own, the rest is free for painting.
- Figure plotters: none: 0x88CF draws them into the view buffer 0x6C00, which 0x98F8, 0x9966 and 0x84C3 copy to the screen (sparks alone, 0xB4EB, are dots of their own)
- Over the figures: in the buffer, 0x82D1 (scenery in front) and 0x8665 (the frame of hexagons); the build takes those dots out of the sprites
- Default 1: met: every thing in the view and every spark is a sprite, its pattern made each pass from the game's own picture
- Default 2: met: city, frame, panel and texts stay on the ULA; buffer and screen hold the bare scenery
- Default 3: met: the game's own order, later figures in front; scenery in front hides its part
- Default 4: met: one fixed colour a kind, taken from the record that is drawn, never from the screen's cells
- Default 5: met: a figure shows in the cells the game's own rectangle copies show, and no longer
- Edges: figures are cut to the view (16..239 x 16..143), as the original's plotter and copies cut them
- Hide: full copies, dissolves and clears of the view
- New feature: Every kind of figure keeps its own colour
- New feature: Outline round each figure, can be switched off
- Joystick: none: no read of port 0x1F was found in the game's banks
- Look moment 1: the machine half behind the fence and the bushes: white where it shows, cut by the same posts as in the original, where it is yellow on yellow.
- Look moment 2: the same place, the arrows bright in both; fence and bushes in front, no square.
- Look moment 3: as moment 2, the face in the panel at the same picture.
- Look moment 4: as moment 2, the arrows white in both; scenery, hexagon frame and panel as in the original.
- Burst: lit dots white, cleared dots black, at the original's places. A black cleared dot lies on lit scenery and is seen, though the cell's paper is black. Where a later spark renews the same byte, the original loses an earlier dot and the build still shows it until that spark ends its step (153 dots over two bursts).
- Pace start: 200-210:SPACE; 600-610:SPACE; 2600-2610:L
- Pace keys: L
- Pace pass: 0xA8CB
- Pace state: 0xA171, 0xA172
- Pace state is the machine's place (first record at 0xA170, bytes 1 and 2). The insects take other ways from run to run, so without it the meter compares two different scenes (0.9542 with build 6d73d6fe); with it, 600 updates in lockstep, 1.0297 (both with key P).
- Pace loop: none: the play loop waits for nothing, so what the code costs is the speed; the HALT at 0x9130 (loop 0x9118) is no wait with hook work
- Pace loop: 0x84CC: not measured: looppace sees no wait with hook work in 60,000 frames; the hook behind the HALT stands in for one of the site's six delays and takes that delay's time
- Pace loop: 0x847D: not measured: the same; the dissolve runs once when a view is made anew, and its hook's time stands in the account of the next line
- Pace: hooks and their waits take 0.9972 of the replaced code's time (whole recording, simulator); time won by the fast loops pays for making the pictures, the rest is waited out at a pass. R is read at 0x914E and 0xB2F0 and kept, so no constant is needed for measuring.
- Pace per pass, same state in both (simulator): free run with key P held 0.9997 of 549 passes, every 40 passes 0.995 or more; two bursts 0.9962 over 92 passes, the first passes of a burst down to 0.94, won back in the next ones (a spark hook is 588 T against 26 T).
- Blitter evaluation: not used: making the patterns, not moving them, takes the time; 4 patterns a figure, two halves of 60 patterns, at most 66 sprites in the first 9,000 frames (docs/DDMA.md).
- Speed revisit: 2026-12-28, pace 0.9871 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; h not judged: no figure of the original could be told from its scenery at any moment (8 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 0.99 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 0.99 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [kb lesson.start-up-recipe-worked-out-by-content] worked: 1.1: all 24 pictures worked out with no dot of our own, 0.3 s at start-up; the mask stands in every second byte, the clear bits are the body.
- [local: at B1 hooks; cost not measured; interrupts] failed: a first version held interrupts off in every hook and asked the video line before long work: 60 short hooks a pass would still have lost about one interrupt in three passes (worked out, not measured).
- [local: the outline of a figure cut by scenery in this plotter] failed: leaving off outline dots with no body dot beside them on show: the game's mask clears them, and an earlier figure showed through.
- [local: how this game copies screen rectangles of things] failed: showing every figure of the buffer at a pass: the game does not copy a new thing's figure at once.
- [local: scenery in front; columns] failed: taking a piece as four columns wide: the game's loop had some of its stores switched off, and an earlier figure lost up to 42 dots (10 screens in 35,793). Read a loop's patched instructions, not only its data.
- [local: screen rectangles; whole or not at all] failed: showing or hiding a figure whole: a new thing's rectangle can cover its upper lines only (frame 79614). Cells are the unit.
- [local: unit cases; the game's copier] worked: the original's copy routine, run on a buffer full of ink, tells which cells a pass renews: a truth for made-up things without writing the sums twice.
- [local: checks that start in the middle of a game] failed: making the check's pictures from a stretch's own start state: another bank can be paged at 0xC000, and the handler's repair of the two bytes at SP may still be due. worked: the pictures from the snapshot the build is made from.
- [local: interrupt tests; one spacing] failed: unit cases with an interrupt every 37 instructions passed with a race in the paging; other spacings hit it.
- [local: where this game's start-up code leaves free bytes] worked: the start-up tail's bytes can hold run-time code if the first hook, not the loader, puts it there.
- [local: this plotter switches its columns by patched stores] worked: a plotter that switches its columns by patching LD (HL),A to NOP needs no hook to stop drawing: make its table say NOP; time and R stay.
- [local: meter below the minimum, moving creatures differ between runs] worked: time every hook against the replaced code from one state per pass before changing any code; the hooks were not the cost.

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
- 2026-12-28 whole recording with these builds passed (586,944 frames, 188,386 screens, 14 of 14 planted faults), 0.9994 of the original's speed in JNext (worst third 0.9985); looppace: cannot say (no wait with hook work).
- 2026-12-29 pace and burst looked at again: no code change; Pace state named.
- 2026-12-29 stretches of the recording that start in the middle of the game: a fault of the check, not of the build. A start state can have another bank than 0 at 0xC000, or the interrupt's return address inside a picture or the frame (the handler puts the two bytes back); the check now makes its pictures and frame from the snapshot the build is made from, and judges each recording by its own checks. The builds are unchanged.
- 2026-12-29 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
