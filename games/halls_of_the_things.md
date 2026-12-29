# Halls of the Things (48K, overhead maze on eight floors)

Techniques: none (no card applied as a recipe: one plotter, one sprite a cell; R kept as patch.preserve-r says)

## Next session
Stage: B2 passed, beta 1.0; 1.1 (pictures made at start-up) built, its whole verify owed. Next: a test on a board. Inputs: halls_of_the_things.z80 and its recording.

1.1: the sprite pictures are made from the game at start-up. Play code as 1.0 (builds compared byte for byte: only the picture maker, its recipe, the picture banks and the start differ); the speed figure was measured on 1.0.

## Snapshot and start (0b)
48K; PC 25081 (0x61F9, a key wait); IM 1, DI (the game runs with interrupts off); SP 0xFFF4; border 0. Plain .nex: tail at 0x5B01; simulated boot OK. Keys in the recording: SPACE (frame 84) from the start state, then Z, N, K, M, O, X, P, F, CAPS SHIFT, 1, H in play (read from replayed port reads).
- Recording proof: 79/79 chunks of Halls of the Things (1983)(Crystal Computing).z80 in the recording's start RAM (100%; needs 40): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes (preview: a two-cell walker with a yellow head and purple body, small creatures, red creatures, cell trails). Colour is per cell; survey clash NONE (0.0% of frames): the gain is figure colour and the smooth-view route (cell steps).
GATE: CHECK - CALL sites never reached (see the lines below).
- Open call 24656 -> 24814 (0x6050 -> 0x60EE): none. role unknown (read the code), 6144 pixel / 768 attribute bytes; no machine search reached it. Disposition: entry: `0x6050 CALL 0x60EE`; the text module then draws each letter by `0x60F7 CALL 0x7003`, `0x7003 JP 0x7834`: A = the code, as at every call of the plotter, where the hook stands
- Open call 24669 -> 24814 (0x605D -> 0x60EE): none. role unknown (read the code), 6144 pixel / 768 attribute bytes; no machine search reached it. Disposition: entry: `0x605D CALL 0x60EE`; the text module then draws each letter by `0x60F7 CALL 0x7003`, `0x7003 JP 0x7834`: A = the code, as at every call of the plotter, where the hook stands
- Open call 24791 -> 24814 (0x60D7 -> 0x60EE): none. role unknown (read the code), 6144 pixel / 768 attribute bytes; no machine search reached it. Disposition: entry: `0x60D7 CALL 0x60EE`; the text module then draws each letter by `0x60F7 CALL 0x7003`, `0x7003 JP 0x7834`: A = the code, as at every call of the plotter, where the hook stands
- Open call 24797 -> 24814 (0x60DD -> 0x60EE): none. role unknown (read the code), 6144 pixel / 768 attribute bytes; no machine search reached it. Disposition: entry: `0x60DD CALL 0x60EE`; the text module then draws each letter by `0x60F7 CALL 0x7003`, `0x7003 JP 0x7834`: A = the code, as at every call of the plotter, where the hook stands
- Open call 26106 -> 24814 (0x65FA -> 0x60EE): none. role unknown (read the code), 6144 pixel / 768 attribute bytes; no machine search reached it. Disposition: entry: `0x65FA CALL Z,0x60EE`; the text module then draws each letter by `0x60F7 CALL 0x7003`, `0x7003 JP 0x7834`: A = the code, as at every call of the plotter, where the hook stands
- Open call 26358 -> 24814 (0x66F6 -> 0x60EE): none. role unknown (read the code), 6144 pixel / 768 attribute bytes; no machine search reached it. Disposition: entry: `0x66F6 CALL 0x60EE`; the text module then draws each letter by `0x60F7 CALL 0x7003`, `0x7003 JP 0x7834`: A = the code, as at every call of the plotter, where the hook stands
- Open call 29979 -> 30772 (0x751B -> 0x7834): none. the survey reads character printer from a code signature (read the code), 855184 pixel / 106898 attribute bytes; machine search: 334675 frames explored from 5 start(s); nearest code run: 7 bytes away at 29972 (0x7514); prompts answered: 12. Disposition: entry: `0x751B CALL NC,0x7834`: the hook stands at the plotter's first byte and takes A and the place as every caller gives them
- Open call 35760 -> 35941 (0x8BB0 -> 0x8C65): none. the survey reads rectangle filler from a code signature (read the code), 67584 pixel / 8448 attribute bytes; no machine search reached it. Disposition: entry: `0x8BB0 CALL 0x8C65`: the routine takes no argument (`0x8C65 LD HL,0x4000`, `0x8C70 LDIR`: it clears the screen); hooked there
- Open call 35792 -> 35941 (0x8BD0 -> 0x8C65): none. the survey reads rectangle filler from a code signature (read the code), 67584 pixel / 8448 attribute bytes; machine search: 334675 frames explored from 5 start(s); nearest code run: 2 bytes away at 35790 (0x8BCE); prompts answered: 12. Disposition: entry: `0x8BD0 CALL 0x8C65`: the routine takes no argument (`0x8C65 LD HL,0x4000`, `0x8C70 LDIR`: it clears the screen); hooked there
- Machine-played calls: 2 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: cell plotter 0x7834 (104717 calls, 30 CALL sites, one JP) writes 8 pixel bytes and an attribute a call: graphics address from a table at 0x8F40 by code, colour from a table at 0x6800 (0x783A-0x783D). It draws scenery and figures alike.
- observed: 0x8C65 fills rectangles; 0x7003 prints text (24 calls).
- observed: 0x7793 (CALLs 0x776B, 0x77FC, 0x7B96, 0x8A26, 0x8BF4; JPs 0x76CC, 0x77F9) and 0x77B7 (CALL 0x868D) draw a two-cell figure: codes 0xA8 + 2 * (byte 0x710D) and the next, at the position in 0x710E; 0x7793 also writes the two codes into the map at (0x7105), rows 128 apart.
- observed: no interrupt accepted in 15001 frames; the game reads R at many sites for random numbers (AND after LD A,R; LD R,A at 0x8C18): keep R where a replay must match.
- inferred: 0x7793 / 0x77B7 draw the player (position and facing in one record, map written with it; fits the walker in the preview).
- unknown: the plot calls of the creatures and arrows; the per-pass address for the pace measure; hook page slot; floors and states beyond the first 15000 frames.

## Patch plan (STANDARD 4-5)
- Routine 0x7834: figure plotter. Evidence: 0x785E LD (DE),A
- Routine 0x8C65: other. Evidence: 0x8C70 LDIR
- Routine 0x61AE: other. Evidence: 0x61B9 LDIR
- Draws: 0x7834 (A = code, H = row 0-23, L = column 0-31) puts up every cell, straight on the screen, no buffer, no frame wait, interrupts off: 8 bytes of the code's picture (0x6800 + 8 x code) replace the cell; the colour is the code's byte at 0x6800 + code, or 7 when 0x8F32 is not 0 (the game's white mode). A scroll (0x7BE9) replots all 768 cells.
- Design: 0x7834 jumps to the same routine in free memory (0xEE00, its rows unrolled). A figure code leaves its cell's eight bytes empty, writes the colour as the game does, and shows a ready-made 16 x 16 picture. Sprites belong to cells: a map of 768 bytes holds each cell's sprite number; a plot of something else over it frees it. The three screen clears are CALLs that hide every sprite first.
- Chosen: none: own design (no card: one plotter, one cell a figure). Rejected: a copy of the screen (every T counts: the game has no frame wait).
- Blitter evaluation: not used: a cell is 8 bytes and all patterns are loaded at the start.
- Default 1: met: every figure code is a sprite (arrows, bolts, fireballs, player, creatures, heap, flames, sword); pictures ready-made in the .nex
- Default 2: met: walls, items, barriers and text stay on the screen
- Default 3: met: the game's own order: one figure a cell, the last plot wins
- Default 4: met: one fixed colour a kind, the game's own byte for its codes; white in the game's white mode
- Default 5: met: a sprite goes when its cell is plotted with something else and at every screen clear
- Player colour: game ink 7, bright 0: the colour byte of codes 0xA8-0xAF (0x68A8) is 07.
- Figure outline: shape: 1 dot up, down, left, right, black, always in the patterns; NXC option `No figure outlines` (patterns only). It shows against the green walls, not on black paper. The player's two cells are outlined as one figure.
- Figure colours: arrow 07 white, spark 47 bright white, fireball 42 red, player 07, thing 43 bright magenta, heap 06 yellow, flames 42, sword 07: the game's table bytes, one a kind, none read from the screen. Inside (gaps a drawing closes) black, open gaps see-through. Entries 4-15 of each sixteen are free for painting (12).
- Figure plotters: 0x7834-0x7888: the one plotter puts every cell, scenery and figure alike; a window over a figure is a plot of its cell, which takes the sprite away
- Over the figures: nothing: a cell holds one thing; a sprite's 1-dot outline covers one dot line of a neighbouring cell.
- Player figure: frame 1500, 80,96-87,111: two stacked cells at the position bytes 0x710E (x 10, y 12); codes 0xA8 + 2 x direction (0x710D) and the next, moved by the keys
- See-through effect: no: 0x7834 replaces the whole cell (0x785E LD (DE),A, eight rows), nothing shows through a figure in the original
- Hide: the three screen clears (0x8C65, 0x61AE, 0x5CAE) and a plot of a non-figure code over the cell.
- Hidden records: none: no figure code has ink and paper alike.
- Design asks: effects, outlines, items
- Clean scenery: not: one plotter writes each cell with its own colour byte, so the scenery has no colour clash to take away; the cell under a figure is empty
- Sprites: 127 cells can hold one (most seen 21 in the recording); if none is left the game's own routine draws the figure on the screen.
- Effects: none beyond the figures above.
- New feature: Figures are solid, with an outline, over the walls
- R: the game reads R for its random numbers; every path of the hooks leaves R as the original does (98 fetches a plot, 99 in the white mode; 1 for a clear's LD HL).
- ROM: the game reads 48K ROM bytes: 0x7326 (CP (IY+0), a coin flip the maze building takes by carry; 104 addresses 0x0906-0x3AFF in the recording), 0x8289 (0x001A), 0x82F7/0x82F9 and 0x8432/0x8434 (0x0100-0x0102). The Next's own ROM3 differs in 5,131 bytes of 0x0906-0x3AFF and at 0x001A, so both builds carry Sinclair's whole ROM as alt ROM; the only bytes of their own (register block, kept tail) stand at 0x3C80-0x3CEF, above every address read. Proof owed: the rom_paths line of the whole verify.
- Look moment 1: player at the left wall, head and both legs as the original; walls, doors, ladders the same.
- Look moment 2: the original is half through drawing him (legs only), the build shows him whole at the same place.
- Look moment 3: as moment 1, the same.
- Look moment 4: as moment 1, the same.
- Memory: hooks 0xEE00-0xEFDD, tables and map 0xF000-0xF77F: zeros at the start and never written by the game in the recording.
- Routine lines: none: no routine of another game is used.
- Joystick: none: not looked at.
- Pace start: 83:SPACE; 456-472:Z; 481-498:N; 623-627:N; 663:N; 771-776:Z; 811:SPACE; 875-881:Z; 945-950:K; 1058-1077:M; 1179-1188:O; 1227:SPACE; 1271-1276:M; 1283-1299:Z
- Pace keys: Z, N, K, M
- Pace pass: 0x8BFD
- Pace third: quiet 0.8968: drift: from the first update on the two runs are in different games (the creatures go by random numbers): passes of 25154, 17815, 17400 T against 13426, 17808, 20815; the same kind of pass costs the same in both (9546, 13204, 13461, 23401 T); from equal states 1.035
- Pace: no frame wait, so the hooks' time is the game's: by instruction list at 3.5 MHz a plain cell -5 T of 748, a new figure +147, a kept one +85, a freed one +124. The busy case is the scroll (768 plain plots).
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-28, pace 0.9969 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 1300, (15, 151): look there); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [none: 1.1 uses the start-up picture maker with a recipe by hand; nothing new beyond Batty's lesson and the shared card] worked: none
- [none: the recording held and the survey needed no retry] failed: none this stage.
- [local: sprites owned by cells, at the one plotter] worked: the whole screen is the build's screen plus the sprites' body dots at every frame end, which makes the verify exact.
- [local: nop padding in one branch to even out R] worked: where the original's longer branch is one fetch longer, pad the hook's branch so that one constant a path keeps R.
- [local: this game only, needs checking at design] worked: disassembling the callers of the single cell plotter found the two-cell figure draw with its position and facing bytes.

## Friction
- reuse: [none: survey, dis and refs were enough]
- retries: [local: the design stage's form] five stops for the wording of notes lines (evidence must be the writing instruction, three plan lines missing, the branch name with underscores); no run lost
- environment: [none: no git or harness workaround]
- hand-rolled: [local: a short outside script listed the keys the recording presses]
- scratch: [none: the key lister was dropped and stays outside the checkout]

## Technique use
- patch.tail-restore: used: the start-up tail stands in the printer buffer and is put back
- patch.preserve-r: used: a constant added to R at the end of each path

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-28 engine built from the checked design (sprites by cell, ready-made pictures, paintable); whole recording (198,131 frames) identical at the first run.
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
