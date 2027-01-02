# Batty (128K, bat and ball brick breaker over a patterned background)

Techniques: none (no card applied as a recipe: the draws are left out, the game's own rectangle copy brings the ready-made sprites)

## Next session
Stage: B2 passed, beta 1.0; 1.1 (pictures made at start-up) built, whole verify passed. Next: a test on a board. A1, B1 and B2 passed; whole recording and the ROM paths verified; pictures looked at on JNext and OverSpec.

1.1: the sprite pictures are made from the game at start-up. Play code as 1.0 (builds compared byte for byte: only the picture maker, its recipe, the picture banks and the start differ); the speed figure was measured on 1.0.

## Snapshot and start (0b)
128K; PC 37522 (0x9292); IM 1, DI, I = 0x3F; up to 26 bytes below the interrupted SP; border 0. Plain: batty.nex: 0x5B00-0x5BFF kept (3 bytes the game reads there, first 0x5B66); start-up tail at 0x5FB9; boot check batty.boot_check.
- ROM: every build carries the 128K's ROM 1 and ROM 0 as the alternate ROM (record "plain_rom": "128"). The original runs ROM code from its IM 1 interrupt alone (whole recording: 256 addresses, 0x0038-0x39A9 and 0x3A42-0x3AD6 of ROM 1); FLAGS (0x5C3B) bit 4 is set.
- ROM, the fault without it (OverSpec): NextZXOS's ROM takes that bit to 0x387F, pages bank 7 and counts down 0xE600 (the game's buffer); the machine reset to BASIC about 100 frames into round 1. Clearing the bit by hand cured it.
- MD5: plain 5abc726e263fae780395ad975d796e98, sprites ff3b66ed118fdd12eb2f66e07e854cb2, no outlines 00ed2b4b6e10837adbec4e9b409cc94b.
- Recording proof: 55/85 chunks of Batty (1987)(Hit-Pak).z80 in the recording's start RAM (65%; needs 43): proved, the recording holds the file to process
- Snapshot code: the differing bytes (8 in the last survey) are the game's own play state, not a patch: keep. Each is written by the game (0x97D0 by 0x97AD, 0xB550 by 0xB4F9, 0xB606 by 0xB5FD, 0xB616-0xB635 and 0xB63B by 0xB4F2-0xB62F) or is the pointer word at 0xB793 (LD (0xB793),IY at 0xB9B1).

## Suitability and coverage (stage 0)
- Moving figures: yes (preview.png and recording frames: bat, ball, falling items and aliens over a patterned play area). GATE: CHECK - 2 CALL sites to screen writers never reached (open calls below). Clash CLEAR (1.0% of frames).
- Gameplay reached: yes (rounds 1 to 5 in the recording's first 15000 frames; 61807 frames in all, the rest not surveyed).
- Open call 38747 -> 40180 (0x975B -> 0x9CF4): none. the survey reads screen copier from a code signature (read the code), 8140 pixel / 0 attribute bytes; machine search: 404588 frames explored from 8 start(s) (the snapshot; batty.rzx frame 13480; batty.rzx frame 13499; batty.rzx frame 14680; batty.rzx frame 14699; batty.rzx frame 14955; batty.rzx frame 14974; batty.rzx frame 14999); nearest code run: 5 bytes away at 38742 (0x9756); prompts answered: 38. Disposition: fallback: `0x975B CALL 0x9CF4` with HL = 0x1510, BC = 0x0608, a fixed box: the game's own copy of a box of the buffer to the screen stays as it is; the buffer holds the bare scenery, the sprites follow the records alone
- Open call 48169 -> 40180 (0xBC29 -> 0x9CF4): none. the survey reads screen copier from a code signature (read the code), 8140 pixel / 0 attribute bytes; machine search: 404588 frames explored from 8 start(s) (the snapshot; batty.rzx frame 13480; batty.rzx frame 13499; batty.rzx frame 14680; batty.rzx frame 14699; batty.rzx frame 14955; batty.rzx frame 14974; batty.rzx frame 14999); nearest code run: 7 bytes away at 48176 (0xBC30); prompts answered: 38. Disposition: fallback: `0xBC29 CALL 0x9CF4` with BC = 0x0417, the box round the record at (0x8E70): the game's own copy of a box of the buffer to the screen stays as it is; the buffer holds the bare scenery, the sprites follow the records alone
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 128K snapshot run as one memory view (bank 0 at 0xC000, screen bank 5 only, no memory paging seen; OUT (C) writes are present). IM 1 (ROM 0x0038), 11688 interrupts in 15001 frames, IY kept for the ROM handler, SP near 0x5FFE; pace frame-wait.
- observed: copier 0x9C25 (92% of pixel bytes, LDI runs) from 0xE900-0xF13F, 0xDB00-0xE23F and 0x9AC0-0x9BBF; back-buffer writers 0x9910 and 0x989A, 0xB684, 0xAD69; small figure writers 0xB6A9 (13 bytes a call) and 0xADBC; 0x974A and 0x9CF4 block copies; 0xBDCF full screens.
- observed: 65 self-modified bytes (1 opcode); printer buffer read before write at 0x5B66 (keep_printer_buffer; tail elsewhere, plain conversion used 0x5CDE).
- observed: Start key 0 from the recording's high score screen (simulator: 0x9C25 1140 passes in 600 frames); SPACE, ENTER and 1 do not start.
- inferred: the bat is the player figure; figures and bricks are composed into back buffers and shown by 0x9C25; colours are per cell.
- unknown: which writers draw bat, ball, aliens and items; the movement keys; how 0x9910 and 0x989A split scenery from figures; rounds past the first 15000 frames.

## Patch plan (STANDARD 4-5)
- Routine 0x9C25: screen copier. Evidence: 0x9D1E LDI
- Routine 0x9910: figure plotter. Evidence: 0x99EF LD (HL),A
- Routine 0xB8E6: pixel plotter. Evidence: 0xB91D LD (DE),A
- Render model: each pass saves the background under the records (0x97DE), draws the 11 records of 22 bytes at 0x9AD0 into the buffer as (screen or mask) xor dark, copies each record's changed rectangle to the screen (0x9C25) and puts the background back (0x989A). A pass waits at the HALT 0xBB37 only when not busy.
- Chosen: none: own design (ready-made pictures, the draw left out, its time given back). Rejected: blitting at run time (the pictures are all known).
- Figure plotters: none: 0x9992 draws them into the buffer 0xDA00 (the build leaves it out), which 0x9C25 copies to the screen
- Design: CALL at 0x9992 notes the figure's ready-made picture and leaves the draw out, waiting and counting R for what it took (formula by width, lines, shift, clipping and the page carry); CALL at 0x9C2F (a record's rectangle copy) writes that record's sprites; the lights (0xB8E6) are two one-dot sprites in front; records gone lose their sprites at the pass hooks (0xBB54, 0xBBC3, 0xBD13, 0xBC55); the two screen clears (0x97B4, 0x97C3) and the full copy (0xBDCF) turn every sprite off.
- Pictures: 61 and the light dot in 107 patterns of 128 (one bank, uploaded at start); the header 0x891C is listed twice (12 lines: capsule; 27: the rocket pack).
- Depth: record order, later records in front (4 sprites a record), lights in front of all.
- Default 1: met: every record the plotter draws except type 3 (magnets, panel) is a sprite from a ready-made picture; both bats (records 5 and 6)
- Default 2: met: bricks and their shadows, panel, score and magnets stay on the ULA
- Default 3: met: record order
- Default 4: met: bat, ball, capsules, shots, bursts and points dark white; aliens and their bursts dark magenta; fixed, by the record's type
- Default 5: met: a figure is on show from its rectangle copy to the next; none after a clear
- Blitter evaluation: the 107 patterns (13,696 bytes) go up once at the start; in play 0 pattern bytes a frame are copied, a sprite costs 5 attribute bytes (about 120 T at 28 MHz), so DMA (docs/DDMA.md) would save 0 T a pass.
- Design asks: effects, outlines, items
- See-through effect: no: the masks blank the body (0x9910: (screen or mask) xor dark); the dithered black shadows are black dots of the pictures and stay so, over coloured bricks too
- Player colour: dark white: the original draws the bat in the cells' ink (no colour of its own); no floor or brick is dark white.
- Player figure: frame 1153, 176,173-202,182: record 6 (type 1, x 172, y 173), the bat the keys move; the shadow at its right and foot is outside the box
- Figure outline: mask: the art's own black line (black dots beside a lit dot) as outline dots; NXC option `No figure outlines`; the black shadow dots are inside dots and stay.
- Figure colours: one fixed colour a kind; body 1, inside 2, outline 3; entries 4-15 free for painting (12).
- Masks: the pictures' own mask planes
- Drawn over figures: 0xB8E6-0xB967: the two running lights on the bat; the build shows each as a one-dot sprite of its own in front
- Clean scenery: possible: the buffer 0xDA00 holds floor, bricks and shadows alone once the figures' draws are left out, one colour byte a cell as in the original
- Hide: screen clears and the whole-buffer copy; records of type 0
- Edges: no clip at x 248 (the dots go over the right wall as in the original); sprites end at x 255 and line 192
- New feature: Figures keep their own colours over the bricks
- Interrupts: off in every hook
- Joystick: none: the game reads Kempston itself (0xA1EC IN A,(0x1F), when 0xB7EF is 1: its own menu)
- Pace start: 45-50:3; 61-70:0
- Look moment 1: double play, round 1: both bats and the ball at the same places, dark white with their own black lines; the ball's black shadow and the dithered shadows under the bats as in the original; bricks, magnets, scores the same.
- Look moment 2: ball low at the right, its shadow beside it; two bricks gone in both; one spare bat left in both.
- Look moment 3: the ball on the left bat before the shot: the same place, no hole and no square round either.
- Look moment 4: between two lives: no bat, no ball in both, the magnet and the bricks the same; nothing left behind.
- Mouse: patch x BA9F (9B56) 08..F8-(9B60) by 4; left+right+middle BA92 (8ED9)|10; org CC20; ram CD10; never pages: 0x9B56 is the bat's place, 0x9B60 its width, 0x8ED9 bit 4 fire; "Mouse option" below
- Player keys: mouse: moves the bat, in double play the left one, any of its three buttons launches and fires
- Player keys: switch: tick Mouse on the patch's menu
- Player keys: start: 1, 2 or 3 on the game's menu, then 0, with one player D left, F right, SPACE launches and fires
- Pace keys: D, F, SPACE
- Pace pass: 0xBB54
- Pace: 15 % of the passes skip the HALT; simulator, first 5,000 frames: a main-loop pass takes, original over build, 1.0009 (worst third 1.0004), passes without HALT 1.004.
- Pace loop: 0xBBBE: 1.0000 worked out over the recording: 536 waits, 536 with hook work, 0 end a frame late
- Sprite timing: sprites change where their rectangle is copied; first 6,000 frames: 14,750 copies, in 289 (2 %) the beam was in the figure during the copy (at most 6,477 T): there those lines may show the sprite one frame ahead of where the original's figure changes.
- Left better than the original: a hard brick's glint is drawn over a small falling piece and wipes it for about 12 frames (frame 8180); the sprite stays whole.
- Two players: simulator run from the menu (key 3, then 0): 515 passes with both bats and both pairs of lights, no failure; not in the recording.
- Original flaw not copied: a figure whose bytes pass the line's end is drawn by the original into wrong lines of the buffer; the sprite shows the whole figure.
- Emulators (these MD5s): OverSpec plays, plain and sprites, through game over back to the menu; JNext pictures beside the original right, speed 0.9999.
- Not proven: name entry (no run reached it); the whole recording with these builds; hardware.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-28, pace 0.9991 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 1 of 3 figure(s), never read at any moment (first frame 371 at (176, 175): a line with corners that the original has too: drawn by the game, or its mask's surround (then up, down, left, right only)); the outline of 1 black figure(s) beside outlined ones (first frame 371 at (103, 106)): a black outline would look the same: look; h not judged: no figure of the original could be told from its scenery at any moment (10 figure(s), the build keeps them on its own screen too, or the moments are out of step): look for filled gaps in the pictures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Mouse option
Off by default: two hooks at 0xCC20, 6 bytes of RAM at 0xCD10, and the two sites. The published patch is 1.1, so the option comes with patch version 1.2.
- 0xBA9F LD IX,0x9B54: once a pass, just before the game moves that bat (0x9F64). Nothing jumps to it. The place goes to 8 at the left and 0xF8 less the bat's width (0x9B60) at the right, the keys' own walls: 220 for the
  bat of 28 dots, 204 for the long one of 44. A fixed last place cannot do both: past 0xD3 place and width of the long bat pass 255 and the game's wall test (0xACBC) lets it through; the first trial stopped at 0xD3 for that.
- Steps of 4 (`by 4`): the game draws the bat at every fourth dot only and moves it by 4 with the keys; between them picture and place would differ by up to 3 dots. A tremble of 1 to 3 counts moves nothing.
- 0xBA92 LD HL,(0x8D46): right after the only call of the input routine in play (0xA161). Every control choice has been read there: 0xA26C is not reached by the left player's keys in double play (they end at 0xA19A).
  The right player's fire is read later (0xA19E) and does not see the mouse. The name entry reads 0x8ED9 by itself: keys only.
- One player and two players in turn: the mouse is the bat of whoever plays. Double play: it moves the left bat, up to the middle (0xACCE); the right bat keeps its keys or joystick. Pushed against the middle,
  the left bat can be up to 24 dots too far right for the time the game looks for a capsule (4 with the keys); it is drawn at the middle.
- No other loop moves the bat: 0x9F64 is called at 0xBAA4 and 0xBAC5 only, and 0x9B56 is written by name at the round's start alone. While a life is lost another loop runs (0xBB97), without the bat's move.
- Free memory and paging, whole recording (61,807 frames): a pattern in 0xCC20-0xCD1F stays as it was and the rest of the memory is the same at all 618 moments compared; no OUT to 0x7FFD. The sprite hooks end at 0xCC18.
- Results, 2027-01-02. The 1.1 builds keep their MD5s; the option adds 5f365a3f1d04bb9404d25f902ba41398 (sprites). `python -m nexclash.mouse trial`, split 300, x=9B56, left, right and middle=8ED9:10, start "45-50:1; 61-70:0" and the same with 2 and 3: all pass.
- Two emulators, this exact build. OverSpec: both walls with the short and the long bat, in one-player and in double play; the ball held on the bat goes with it; each button launches and fires the laser (the laser set by a poke);
  D, F and SPACE work too; the mouse followed the ball for 1,200 frames. MAME 0.289 (its mouse gives about half the counts): the same walls, launch, laser, long bat and play, one player and double play. The long bat also came by play.
- Mouse not touched, OverSpec, 1,200 frames with keys: place, ball, shots and pass counter equal to the 1.1 sprite build's at every 20th frame, and the last picture equal.
- Not tested: a real mouse, a board, the name entry, a whole game.

## Lessons
- [local: at the mouse trial; cost not measured; the long bat at the right wall] failed: a fixed last place of 0xD3 stopped the short bat too early, and past it the long bat's place and width pass 255 and the game's wall test lets it through; the right wall is taken from the bat's width.
- [none: 1.1 uses the start-up picture maker with a recipe by hand; its lesson is the shared card] worked: none
- [local: give back a left-out draw's time by formula] worked: the plotter's T and R are exact functions of width, lines, shift, clipping and the buffer's page carry; fitted from 6,000 frames, compared at every draw.
- [local: at the assembler; cost not measured; local labels after a neg_ label] failed: a neg_ label starts a new local-label scope in the assembler; the labels around it were renamed.
- [local: at the unit cases; cost not measured; made-up states at the right edge] failed: unit cases whose bytes pass the line's end differ from the original (it loses a page carry there); those are compared for time and R only.

- [local: at the emulator runs; cost 1 rebuild; a 128K game that needs its own ROM shows only in OverSpec] worked: JNext and the simulator checks passed on NextZXOS's ROM; OverSpec's reset. Both 128K ROMs (tailplace.bring_rom128, "plain_rom": "128") cured it.

## Friction
- reuse: [local: scaffolding of the technician_ted engine]
- retries: [local: at the first build; cost 4 attempts; the start keys and the snapshot's 128K paging; the recording was dropped once; the evidence line had words after its instruction]
- environment: [none: nothing stood in the way]
- hand-rolled: [local: at the boot check; cost not measured; its own for a build with the 128K's two ROMs] bootcheck.boot_check lays an image over Sinclair's ROM's upper half alone
- scratch: [none: no script is needed again]

## Technique use
- [none: no card chosen; own design]

## Lesson use
- [none: no shared lesson needed changing]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-28 design (A1) and first engine: ready-made pictures, sprites at the rectangle copy, the draw's time given back; short run with unit cases and 12 planted faults passed.
- 2026-12-28 ROM repair: both 128K ROMs in every build (OverSpec reset to BASIC without them); short check 6,000 frames passed, 12 planted faults.
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
