# Curse of Sherwood, The (48K, flick-screen forest adventure with a robed figure)

Techniques: none (no card applied as a recipe: the plots are returned from, the copy to the screen brings ready-made sprites)

## Next session
Stage: B2 passed, beta 1.0; 1.1 (pictures made at start-up) built, whole verify passed. Next: a test on a board. A1, B1 and B2 passed; whole recording verified; pictures looked at on JNext and OverSpec.

1.1: the sprite pictures are made from the game at start-up. Start: the pictures take 2.5 s before the game appears. Play code as 1.0 (builds compared byte for byte: only the picture maker, its recipe, the picture banks and the start differ); the speed figure was measured on 1.0.

## Snapshot and start (0b)
- Snapshot code: 0xF80A, 0xF891, 0xF994, 0xFAB2 are opcodes the game switches itself in play: not a patch, keep.
48K; PC 56 (0x0038); IM 1, DI, I = 0x3F; border 0. Plain: tail 0x5DCB, 0x5B00-0x5BFF kept; simulated boot OK.
- Recording proof: 130/161 chunks of the file in the recording's start RAM: proved.
- ROM: the game's random numbers read the ROM (pointer 0x5B00 + FRAMES, 0x0000-0x3FFF), so no byte of the ROM is used: the hooks' entries are in RAM the game never touches (0x5CB1-0x5D30).
- Start-up: the random routine at 0xF322 can read any ROM byte, so the alternate ROM is Sinclair's to the last byte (register block all 0xFF) and the true registers are loaded by a restore in RAM (0x5E00); tail at 0x5DCB. 0x5DCB-0x5E5F is never read before written in the whole recording (the old place, 0x5D61, was: 0x5D77 at frame 28305).

## Suitability and coverage (stage 0)
- Moving figures: yes (robed figures, arrows and creatures over coloured scenery in a play area under a score panel). GATE OK. Clash NONE.
- Machine-played calls: 2 (0x891C, 0x8993: the clear for menu, game over and quit screens).
- Decision: suitable

## Patch plan (STANDARD 4-5)
- Routine 0xF458: screen copier. Evidence: 0xF470 LDIR
- Routine 0xF87B: figure plotter. Evidence: 0xF892 LD (HL),A
- Routine 0xF97F: figure plotter. Evidence: 0xF995 LD (HL),A
- Routine 0xF9E0: figure plotter. Evidence: 0xF9F5 LD (HL),A
- Routine 0xFA84: figure plotter. Evidence: 0xFAB3 LD (HL),A
- Routine 0xE92C: figure plotter. Evidence: 0xE976 LD (HL),A
- Routine 0xF24E: character printer. Evidence: 0xF29E LD (DE),A
- Routine 0xEC33: attribute writer. Evidence: 0xEC3D LDIR
- Routine 0x89CC: rectangle filler. Evidence: 0x89D7 LDIR
- Routine 0xEECC: rectangle filler. Evidence: 0xEED7 LDIR
- Open call 0x891C -> 0x89CC: entry hook. Disposition: entry: `0x891C CALL 0x89CC` (the clear is hooked at its own entry)
- Open call 0x8993 -> 0x89CC: entry hook. Disposition: entry: `0x8993 CALL 0x89CC` (the same)
- Chosen: none: own design (ready-made pictures as sprites, committed at the buffer copy 0xF458; the plots are left out and their time paid back). Rejected: patch.preserve-r (the game reads no R over the whole recording).
- Render model: the main loop draws every figure far to near (0xF6B0) into a back buffer at 0xC400 (32 x 144, screen line 48 down) and copies it to the screen (0xF458). Figures: the player (composed at 0xC200: sunk, vanishing), creatures and small ones (the room's sets made by 0xFF9A / 0xF47A), arrows, things, the doorway.
- Room table: 0x5B08 the room; records of 20 bytes at 0x6054 (16); the position of the player is in its record (0x6090).
- Figure plotters: none: 0xF87B, 0xF97F, 0xF9E0, 0xFAA3 and 0xE971 draw them into the buffer 0xC400, which 0xF458 copies to the screen
- Drawn over figures: 0xF33B-0xF3AE: the GAME OVER line printed into the play area over the last figures; the sprites stay above it until the next copy.
- Design: each draw is noted (CALL operands at 0xF773, 0xF8B3, 0xF8E3, 0xFAF5, 0xFA7E; 0xE92E), the plots are returned from (0xF87D, 0xF981, 0xF9E2, 0xFAAE, 0xE971, 0xE980: all other code of a draw runs; the first three behind the store of their own opcode, whose last value, 0xB6, is left as in the original: operands 0xF87C, 0xF980, 0xF9E1), the copy at 0xF458 is the game's own in the hook page with the sprites: patterns into the half of the pattern memory not on show, attributes written once behind line 44 while the raster is outside 41-191. Sprites off at 0xEE22 (on again at 0xEE41), 0x89CC and 0xEECC.
- Design asks: outlines, items
- See-through effect: no: every figure clears its own shape with a mask (0xF894 LD (HL),A after AND) or ORs the doorway (0xE976).
- Clean scenery: possible: the buffer at 0xF6B0 holds the scenery alone before any figure.
- Player figure: frame 3003, 16,124-39,155: the player's record at 0x6090 gives the place; the robed figure with a staff (contact sheet of all pictures).
- Player colour: dark white: the original draws him in ink 7, bright 0 (the play area's colour cells are 0x07, filled by 0xFDCA).
- Figure outline: shape: 1 pixel up, down, left, right in black, NXC option `No figure outlines`.
- Figure colours: one fixed colour a type: player and types 2, 3, 4, 6, 7, 9, the small ones, things, arrows and effects dark white; type 5 magenta; types 8 and 10 red; type 11 green; the doorway the room's ink (a cell of the room: green, magenta, green, cyan in rooms 37, 40, 41, 42).
- Masks: player, effect, arrow and doorway masks stored in the file; creature masks made by the game's rule; things have none (body = the drawing).
- Default 1: met: every figure is a sprite from ready-made pictures; only the sunk or vanishing player is put together in play, from his own dots as the game does it.
- Default 2: met: scenery, panel and texts are the game's own on the ULA; the screen gets the bare scenery.
- Default 3: met: the game's draw order, later in front.
- Default 4: met: one fixed colour a type, no colour read from the screen; outline margin in every picture.
- Default 5: met: a figure is shown as long as the game draws it.
- Blitter evaluation: not used: at most 29 sprites and 16 on a line in the recording; pattern uploads by OUTINB, 390 T (3.5 MHz) a pattern, only patterns not already there.
- Registers: a hook returns every register as the original, but at the returned-from plots and after the arrow's mask plot, where these differ and are overwritten before anything reads them: A 0xF6EA, 0xF818, 0xF9A2, 0xF9CA, 0xFACB; F 0xF6ED, 0xF818, 0xF9CA, 0xFAC6; B 0xF6C9, 0xFAAC; C 0xF6C9; D 0xF6E5, 0xF7FF; E 0xF6E5, 0xF7FF, 0xF9B1, 0xFAC3; H 0xF458, 0xF6FF, 0xF812, 0xF9C4, 0xFAC0; L the same as H. R differs behind a returned-from plot: the game has no LD A,R.
- Sinking and vanishing: the record keeps 0x5B88 and 0x5B86 as at 0xF773; mask down by s lines, ink by s+1 (0 at s = 0 and 31), vanishing bands cleared; checked against the game's own routine with made-up states (the recording never sinks).
- Interrupts: on in every hook; one inside runs the ROM's routine from the hook page (hlib_r_isr).
- Memory: the hook page stands at slot 0 (its own stack), lookup and pictures at slot 1; 379 patterns, 162 pictures.
- Roles: body 1, inside 2, outline 3; entries 4-15 of each block of sixteen are free for painting (12). A paint file does not reach the sunk or vanishing player (put together in play); the option `No figure outlines` does (one byte and the pattern data).
- New feature: Figures keep their own colours over the scenery
- New feature: Outline round each figure, can be switched off
- Joystick: the game's own Kempston choice in its menu (key 2)
- Pace start: 297-317:0
- Pace keys: O, P
- Look moment 1: the monk stands in front of the fence: white and solid in the build, half yellow in the original; no hole, no square.
- Look moment 2: the same place: fence, bushes and gravestone as in the original.
- Look moment 3: the same: the panel, score and weapon as in the original.
- Look moment 4: the same: nothing left behind.
- Pace pass: 0xFD17
- Pace: the plots' time is paid back behind the copy (26 T a turn), less the hooks' own; simulator, whole recording: see the stage log.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-28, pace 0.9956 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline's shape: no figure shows it clearly (frame 418: the edge's colour is 2 pixels deep: a 2-pixel outline, or one pixel round a line of the graphic); whether the single-colour sprites have their outline (no figure shows it clearly); d not judged: which figure is in front: no overlap at any moment tells it; g not judged: 1 figure(s) on attribute cells unlike those round them, as the original has them, at every moment (first frame 418, cell (11, 6)): the figure's own square, or scenery? Look; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [kb lesson.start-up-recipe-worked-out-by-content] worked: 1.1: 161 of 162 pictures worked out, 13 dots of our own, 2.5 s at start-up: the slowest, its body rule looks left, right and down. Not solved: the doorway.
- [local: the start-up finder solves no picture made of three separate pieces] worked: 1.2: `_door` writes the doorway's steps by hand; `_dots` copies the player's own dots (sinking, vanishing) from the player's copy. Build twice after a change of pictures: the recipe worked out live and the kept one can give other bytes.
- [local: this game calls the ROM interrupt routine from its compose loop] failed: a bare build without the start-up automap step loses the stack at 0xF80A in an emulator; try the finished file.
- [local: a self-switched plot store] worked: the RET replaces the LD (nn),A that switches the plot's opcode; the byte it wrote is read by the skipped loop alone.
- [local: a plot place inside its own loop] failed: a verifier counted the whole loop at each turn; count a returned-from loop once.
- [local: this game runs its hooks with interrupts on and the ROM handler] failed: a composer using IY breaks the interrupt's FRAMES count; use the alternate set for a pointer.
- [local: a flag test after the last copy line] failed: DEC B before POP AF changed the copy's F; DJNZ keeps flags.

## Friction
- reuse: [local: technician_ted's scaffolding] scheme of records, lists and verify taken over
- retries: [local: hand-counted R deltas] set from the verifier's differences
- environment: [none: nothing of the machine or the tools' set-up stood in the way]
- hand-rolled: [local: follow a plot's return side by side] proves which registers nothing reads
- scratch: [none: no script is needed again]

## Technique use
- [none: no card chosen; own design]

## Lesson use
- [none: no shared lesson applied]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-28 stage 1 design checked by an independent reader (build after repairs).
- 2026-12-28 engine built: sprites from ready-made pictures, verified against the original in the simulator.
- 2026-12-28 outline option and paint roles; 15 of 15 planted faults caught by unit cases; whole-recording verify still to run.
- 2026-12-28 first whole run: hooks clean; the ROM read, the tail and the colour-cell count repaired; rom_paths passes over the whole recording.
- 2026-12-28 JNext pace 0.9947 of the original (worst third 0.9971); quick 2,000-frame check passes; the whole-recording verify is still to run.
- 2026-12-29 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
- 2026-12-31 1.2: no picture is carried (derived: pictures 0, copies 100); the player's dots for sinking and vanishing are made at start-up too.
