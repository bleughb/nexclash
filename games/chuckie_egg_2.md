# chuckie_egg_2 (48K game in a 128K snapshot, A&F Software, platform)

Techniques: none (own design: ready-made sprites over the game's own screen)

## Next session
Stage: B2 passed, beta 1.1 (pictures made at start-up). Next: a test on a board. A1, B1 and B2 passed; whole recording verified as a sample; pictures looked at on JNext and OverSpec.

## Snapshot and start (0b)
128K-mode snapshot: 7FFD 0x10 (ROM 1, bank 0 at the top), PC 0x003A, IM 1. From the first frame the game's own code runs; it reads and runs the 128K's ROM 1 (its IM 1 routine calls 0x386E; map codes 128 up are drawn from 0x3C00), so both builds carry the 128K's two ROMs (record `plain_rom: 128`).

## Suitability and coverage (stage 0)
- Moving figures: likely (the interrupt redraws the records that changed)
- Machine-played calls: 0 (the recording is a person's play)
- Decision: suitable

## Patch plan (STANDARD 4-5)
- Routine 0x8063: figure plotter. Evidence: 0x80A8 LD (HL),A
- Routine 0x807A: attribute writer. Evidence: 0x8082 LD (HL),A
- Routine 0x7FC9: erase. Evidence: 0x804C LD (HL),A
- Routine 0x7DE1: rectangle filler. Evidence: 0x7DEC LDIR
- Routine 0x7E71: character printer. Evidence: 0x7EB5 LD (DE),A
- Routine 0x7F4F: other. Evidence: 0x7F7C LD (HL),A
- Render model: interrupt 0x7ED9-0x7F00 (IM 2) erases (0x7FC9) and OR-draws (0x8063) each record of the list at 0xA41C that changed, then the lying item (record 0xA402); straight to the screen, no buffer. A record not redrawn stays on the screen. Erase and draw are also called outside the interrupt (0x9183/0x9186, 0x97E1/0x97E4, 0x8D9B, 0x8DAD, 0x946B, 0x9567, 0x95E7, 0x9670, 0x9930, 0x994F).
- Records (IY): +0 picture, +2 colour-cell address, +4 screen address, +6 rows, +7 width, +9 ink; 0xA451 Harry, 0xA490 + 26k creatures (k 0-6), 0xA546 the falling item.
- Picture choice: table 0x91B7, index = record +0x0D + frame (0x8E70-0x8E90). Pictures 0xF496, 0xF4C8, 0xF4FA, 0xF53C (table 81-87, smoke puffs by their shape) are drawn by nothing in the whole recording; which record or room sets base 81 is not established. They are listed, so a record that draws one has its sprite.
- Collision: 0x937D reads the screen's DOTS (0x93E3-0x93EE). The build writes every dot the game writes; only colour cells differ, and the verify runs 0x937D at every call with both colours.
- Design: hook at 0x807A (the draw's colour-cell loop: the hook runs it and leaves out the write where a converted figure stands on a cell whose paper is not the ink), 0x7FC9 (erase), 0x7DE1 (clear), CALLs at 0x77A4 and 0x9487 (the two wipes), 0x7EFC (the settle). Sprites change at the settle for the interrupt's list, at once for draws and erases outside it; an erase that a draw follows at once (callers 0x7EEA, 0x9183, 0x97E1) moves nothing. Entries in the game's unused memory 0xA633 up (0xA629-0xA632 is the tenth high score), tail 0xA700; the rest in page 26 at slot 0 with its own stack. Nothing is paged at 0xC000.
- Chosen: none: own design, figures as ready-made sprites over the screen the game itself draws. Rejected: render.clean-back-buffer (no buffer: the game draws straight to the screen)
- Pictures: 152 in 362 patterns; 128 places hold two halves of 64: a picture is loaded when first shown, the other half when one is full.
- Open call 0x76BF -> 0x7DE1. Disposition: entry: `0x76BF CALL 0x7DE1`, hooked at the clear's entry
- Open call 0x7ABE -> 0x7E71. Disposition: fallback: the tile printer draws scenery, left as the game's
- Open call 0x7C7E -> 0x7E71. Disposition: fallback: the tile printer draws scenery, left as the game's
- Open call 0x7C86 -> 0x7E71. Disposition: fallback: the tile printer draws scenery, left as the game's
- Open call 0x7CCF -> 0x7E71. Disposition: fallback: the tile printer draws scenery, left as the game's
- Open call 0x9183 -> 0x7FC9. Disposition: entry: `0x9183 CALL 0x7FC9`, hooked at the erase's entry
- Open call 0x9186 -> 0x8063. Disposition: entry: `0x9186 CALL 0x8063`, hooked inside the draw
- Open call 0x946B -> 0x7FC9. Disposition: entry: `0x946B CALL 0x7FC9`, hooked at the erase's entry
- Open call 0x9670 -> 0x7FC9. Disposition: entry: `0x9670 CALL 0x7FC9`, hooked at the erase's entry
- Design asks: outlines
- See-through effect: no: the figures are ORed (0x80A8 LD (HL),A) with no mask, how the plotter draws and no designed effect; an enclosed place of up to 24 dots is solid, larger openings, open gaps and the bubbles' glass show the room
- Clean scenery: not: the game draws figures straight over the screen; the sprites cover the figure's own dots
- Player figure: frame 2250, 16,168-23,183: Harry's record 0xA451, looked at in the simulator's picture
- Figure outline: mask: 1 dot up, down, left, right of the drawing, its own palette entry in the room's paper; option `No figure outlines`
- Figure colours: the ink of the record drawn (+9, written at 0x807C-0x8082), bright from the room's byte 0x5C8D or the record; black stays black
- Player colour: game ink 6, bright 0: record +9 of Harry; he keeps the record's own colour
- Figure plotters: 0x8063-0x80B5: OR draw of a figure record
- Drawn over figures: 0x7F4F-0x7F83: the machine animation replaces screen bytes; sprites stay in front
- Default 1: met: Harry, every creature and the falling item are sprites from ready-made pictures
- Default 2: met: the screen keeps every dot the game writes; cells under figures keep the scenery's colour
- Default 3: met: falling item behind, creatures, Harry in front (the game ORs: it has no order)
- Default 4: met: one colour a record, the game's own, never sampled from cells
- Default 5: met: a figure is shown from its draw to its erase or a clear; a record the game hides (ink = paper in all its cells) has none
- Blitter evaluation: not used: a hook lists a record and writes 4-8 colour cells, at most 1,400 T of 3.5 MHz time; the settle at most 3,200 T
- Look moment 1: Harry by the lorry, the bird over the yard: Harry's yellow no longer colours the grass at his feet, which is yellow in the original; the same places and pictures.
- Look moment 2: the bird passes the moon: its tip stays white, in the original it takes the bird's cyan; the bird whole and in one colour.
- Look moment 3: the bird at the right edge of the yard, the star under it untouched; Harry thin and clean before the grass.
- Look moment 4: the bird flies back to the left, its wings as in the original; sign, ladder, lorry and score the same dot for dot.
- New feature: Figures keep their own colour, with no colour clash
- New feature: Thin outline round the figures (option to switch off)
- Joystick: none: the game reads keys that the player defines
- Pace start: 68-72:ENTER, 303-309:ENTER, 553-555:ENTER, 700-710:P
- Pace keys: O, P, SPACE
- Pace pass: 0x77B9
- Pace loop: 0x9CBA: not measured: the menu waits there for a key, nothing moves
- Pace: 1.0000 (simulator, first 4,000 frames, every wait loop); three HALTs a pass, the least spare in a loop with hook work 4,220 T, the hooks add about 1,200 T a frame at 28 MHz
- Interrupts: the game runs with them off but at its HALTs; the hooks switch them off and give them back (the title's IM 1 routine is in ROM at 0x38, under the page).
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-28, pace 1.0000 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it; h not judged: the gaps of 1 of 2 figure(s), never told from the scenery in the sprite's place and pose (first frame 1011 (build frame 1010) at (89, 171)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Proof and limits
- Verify: registers with R at every hook's exit; memory equal but the colour cells left out; sprite layer dot for dot against what the original's draws and erases leave; hit test 0x937D equal with both colours.
- Free memory: every hook call checks that 0xA633-0xA969 stayed zero.
- Not proven: that no other code reads the colour cells (the hit test reads dots); the whole recording; an emulator; the hardware.

## Lessons
- [local: at the rebuild of every game with start-up pictures; cost 1 look; the option's file had other bytes than its record] process: when the shared maker of start-up pictures changes, rebuild every game that uses it, options too, before the merge: a sample had left this one out.
- [local: the draw's colour-cell loop 0x807A as the only draw hook] worked: one hook takes the picture and leaves the ink out; R needs the loop's fetches by the record's rows and width (hlib_r_add).
- [local: cells alike in ink and paper keep the game's write] worked: the game hides its black bats on black that way; writing those cells keeps them hidden and samples nothing.
- [local: a hole in ROM for the hooks' entries] failed: the 128K's ROM 1 has code at 0x386E up, which its IM 1 routine calls; the entries stand in the game's unused memory instead.
- [local: the recipe of the start-up pictures] worked: a closed place is filled from one dot in it that the PC names, no flood from outside: 2.7 s became 0.9 s. failed: at 1.3 s the first key, pressed at frame 68, came while the pictures were made and was lost.

## Technique use
- [none: no card chosen; own design]

## Stage log
- 2026-12-28 design and its independent check.
- 2026-12-29 engine built: unit cases, 15 planted faults, first 3,000 frames identical.
- 2026-12-29 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
- 2026-12-29: the pictures are made at start-up from the game's own banks (nexclash/startpics.py), in 0.86 s; the same picture bytes as before; bytes carried of the game: 46,437 to 101 (hook tables).
- 2026-12-30 the no-outline option builds to other bytes: its pictures are now made at the start like the default's. Game and pictures are the same after the start-up; the record holds the new MD5.

## Friction
- reuse: [local: an engine's Art, look and Next model] copied from another ready-made-picture engine
- retries: [repair: a quick window that ends before the first figure should be stretched by the tool] the 2,000-frame verify ended 4 frames before play; [local: at A1; cost 1 stop; LD (HL),A cited for LD (DE),A] one evidence line
- environment: [local: at build; cost not measured; every heavy place was taken and a queued probe waited without starting]
- hand-rolled: [none: the tools' own builder, checks and model were used]
- scratch: [none: no script is needed again]

## Lesson use
- lesson.figure-colour-cells-read-back-as-map: used: the hit test 0x937D is run at every call with the game's and the build's colour cells and gives the same result
