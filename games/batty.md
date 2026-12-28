# Batty (128K, bat and ball brick breaker over a patterned background)

## Next session
Stage: B2 next. Engine nexclash/batty.py builds; a short run (1,500 frames with unit cases and planted faults) passed on 2026-12-28; the whole recording is owed. Start with: the whole verify, then the emulator runs, then the counted check.

## Snapshot and start (0b)
128K; PC 37522 (0x9292); IM 1, DI, I = 0x3F; up to 26 bytes below the interrupted SP; border 0. Plain: batty.nex: tail at 0x5CDE (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (3 bytes the game reads there, first 0x5B66); simulated boot: not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check). The user tests it on the Next with the stage-1 question.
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
- Figure plotters: 0x9992-0x9ACF: the masked draw of every record's picture into the buffer at 0xDA00 (the build leaves it out)
- Design: CALL at 0x9992 notes the figure's ready-made picture and leaves the draw out, waiting and counting R for what it took (formula by width, lines, shift, clipping and the page carry); CALL at 0x9C2F (a record's rectangle copy) writes that record's sprites; the lights (0xB8E6) are two one-dot sprites in front; records gone lose their sprites at the pass hooks (0xBB54, 0xBBC3, 0xBD13, 0xBC55); the two screen clears (0x97B4, 0x97C3) and the full copy (0xBDCF) turn every sprite off.
- Pictures: 61 and the light dot in 107 patterns of 128 (one bank, uploaded at start); the header 0x891C is listed twice (12 lines: capsule; 27: the rocket pack).
- Depth: record order, later records in front (4 sprites a record), lights in front of all.
- Default 1: met: every record the plotter draws except type 3 (magnets, panel) is a sprite from a ready-made picture; both bats (records 5 and 6)
- Default 2: met: bricks and their shadows, panel, score and magnets stay on the ULA
- Default 3: met: record order
- Default 4: met: bat, ball, capsules, shots, bursts and points dark white; aliens and their bursts dark magenta; fixed, by the record's type
- Default 5: met: a figure is on show from its rectangle copy to the next; none after a clear
- Blitter evaluation: not used because the sprites need no copying at run time (docs/DDMA.md).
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
- Pace keys: D, F, SPACE
- Pace pass: 0xBB54
- Pace: 15 % of the passes skip the HALT; simulator, first 5,000 frames: a main-loop pass takes, original over build, 1.0009 (worst third 1.0004), passes without HALT 1.004.
- Pace loop: 0xBBBE: 1.0000 worked out over the recording: 536 waits, 536 with hook work, 0 end a frame late
- Sprite timing: sprites change where their rectangle is copied; first 6,000 frames: 14,750 copies, in 289 (2 %) the beam was in the figure during the copy (at most 6,477 T): there those lines may show the sprite one frame ahead of where the original's figure changes.
- Left better than the original: a hard brick's glint is drawn over a small falling piece and wipes it for about 12 frames (frame 8180); the sprite stays whole.
- Two players: simulator run from the menu (key 3, then 0): 515 passes with both bats and both pairs of lights, no failure; not in the recording.
- Original flaw not copied: a figure whose bytes pass the line's end is drawn by the original into wrong lines of the buffer; the sprite shows the whole figure.
- Not proven: name entry and the end of the game (no run reached them); the whole recording; any emulator; hardware.
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [local: give back a left-out draw's time by formula] worked: the plotter's T and R are exact functions of width, lines, shift, clipping and the buffer's page carry; fitted from 6,000 frames, compared at every draw.
- [local: local labels after a neg_ label] failed: a neg_ label starts a new local-label scope in the assembler; the labels around it were renamed.
- [local: made-up states at the right edge] failed: unit cases whose bytes pass the line's end differ from the original (it loses a page carry there); those are compared for time and R only.

## Friction
- reuse: [local: scaffolding of the technician_ted engine]
- retries: [local: the start keys and the snapshot's 128K paging took four starts; the recording was dropped once; the evidence line had words after its instruction]
- environment: [none: nothing stood in the way]
- hand-rolled: [local: a boot check for a 128K build without an alt ROM] bootcheck.boot_check needs patch.altrom
- scratch: [none: no script is needed again]

## Technique use
- [none: no card chosen; own design]

## Lesson use
- [none: no shared lesson needed changing]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
- 2026-12-28 design (A1) and first engine: ready-made pictures, sprites at the rectangle copy, the draw's time given back; short run with unit cases and 12 planted faults passed.
