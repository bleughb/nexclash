# Navy Moves (48K, horizontally scrolling action game, part 1 of 2)

Techniques: `patch.display-atomic-switch`, `patch.pace-limiter`, `patch.restore-speed`

## Next session
Stage: B2 (full verifier); B1 done 2026-12-23. Inputs: Navy Moves (Side A tape state).z80 sha256 b8bdafa91da6, navy_moves.rzx sha256 4d94f6831e11. Start with: `python tools/runner.py -d FOLDER next`.

## Snapshot and start (0b)
48K; PC 65021 (0xFDFD); IM 2, DI, I = 0xFE; up to 18 bytes below the interrupted SP; border 0. Plain: Navy Moves (Side A tape state).nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 98/154 chunks of Navy Moves (Side A tape state).z80 in the recording's start RAM (64%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes: the commando on a boat, jumping frogmen, and underwater a diver with sharks and fish. GATE: CHECK, 2 CALL sites not reached.
- File to process: the folder's tape "(Side A).tzx" (MD5 c7eb0139911186f0242ccb926cda6b66, the listed file), loaded on a simulated 48K; the snapshot is that loaded state (waits at the menu).
- Recording: a person's, [RZX navy_load1] (part 1, 47,568 frames, recorded in 128K mode); the survey covers the first 15,000 (boat stage then underwater, real play). Side B is part 2, a separate load ([RZX navy_load2], not surveyed).
- Clash: clear (12.1% of frames).
- Scrolling picture: yes, horizontal: 4 pixels a pass, 118 passes in 900 frames (see Scroll).
- Open call 45128 -> 45103 (0xB048 -> 0xB02F): none. role unknown (read the code), 904666 pixel / 60 attribute bytes; nearest code run: 1 bytes away at 45127 (0xB047). Disposition: fallback: it goes to the key test 0xB02F (0xB045 BIT n,(HL) / RET on the key bytes at 0xFF6C): draws nothing, no hook touches it or any byte it reads
- Open call 53193 -> 45103 (0xCFC9 -> 0xB02F): none. role unknown (read the code), 904666 pixel / 60 attribute bytes; nearest code run: 6 bytes away at 53187 (0xCFC3). Disposition: fallback: it goes to the key test 0xB02F (0xB045 BIT n,(HL) / RET on the key bytes at 0xFF6C): draws nothing, no hook touches it or any byte it reads
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: writers into the buffer: 0xD327 (999,483 bytes: the figure plotter), 0xD4F6 (460,315; underwater scroll), 0xF52A (215,066; clears), 0xC363 (113,661). 0xD49D writes 48 rows straight to the screen.
- observed: IM 2, I = 0xFE, handler at 0xAF3A via 0xFDFD; 81 bytes of code are patched by the game (0xAEFA-0xAF25, 0xB045, 0xB167).
- observed (simulated): from the menu, key 4 (PLAY) starts the boat stage with 08 lives; the recording shows both stages.

## Patch plan (STANDARD 4-5)
- First questions: clash: yes, clear (sharks turn green over the weed, the boat takes the sea's colours). BASIC: no. Edition: 48K, Side A tape = part 1 (zones 1 to 3); part 2 is another load. In play: yes (key 4).
- Structure (read at A1, corrected at B1): the window is 240 x 96 (x 8-247, y 8-103), made in a buffer 0x6482-0x7081 (32 bytes a line, 96 lines) with colours at 0x7082-0x7201 and copied by 0xF553 through line lists (4 bytes a line, a colour row after every eighth): 0xF513 all, 0xF50C without the top two rows, 0xF505 the lower six rows (y 56-103), 0xC712 the monster fight (ten rows, x 72-247). About 7 pictures a second.
- Zone 1 (loop 0xBBFC): buffer emptied (0xF52A), three waves behind (0xE852), boat and man (0xCB19), two waves in front (0xE85E), enemies (0xE896), shots (0xE5F3), copy (0xBC19), sky scrolled 4 pixels on the screen itself (0xD496). Everything through plotter 0xD327. No wait: the processor sets the pace, 7 to 12 frames a pass.
- Zones 2 and 3 (loops 0xBD86 and 0xC6xx, the monster 0xC021 for the crane scene): figures through plotter 0xC3DD, which saves what it covers in a list at 0x5CD0; copy; 0xC363 puts it all back, last first; bubbles back (0xECA4); scroll 4 pixels (0xD4F6), new column (0xD556). 0xBE1A waits until the interrupt has counted 7 frames in 0xAE8C.
- Routine 0xD327: figure plotter. Evidence: 0xD3F2 LD (HL),A
- Routine 0xC3DD: figure plotter. Evidence: 0xC518 LD (HL),A
- Routine 0xC363: erase. Evidence: 0xC398 LDDR
- Routine 0xF553: screen copier. Evidence: 0xF553 LDI
- Routine 0xD496: scroller. Evidence: 0xD4B5 RLD
- Routine 0xD4F6: scroller. Evidence: 0xD50C RLD
- Routine 0xF52A: erase. Evidence: 0xF549 LDIR
- Record of a picture (HL at both plotters): height (bits 0-5; bit 7 = turned round now), width in bytes, then width x height bytes, no mask. 0xD45E turns a picture round in place and flips bit 7. Place: at 0xC3DD D = x in steps of 2 pixels, E = line, both signed: screen x = 8 + 2 x D, y = 8 + E. At 0xD327 E = x in steps of 4, D = line: x = 8 + 4 x E, y = 8 + D.
- Mask: the game makes it while drawing: every line pixel spread by one pixel each way (0xC604; off when 0xC605 is 0), so figures have a black ring but are open inside; the code slips at byte edges (a few ring pixels missing: nexclash/navy_moves.py ring() repeats them). The diver, the small submarine, the player's shots and the monster's head are drawn without it, plain OR (0xC511 = 3): see-through.
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0xF553 LDI writes the shown screen); patch.pace-limiter (the copy at 28 MHz); patch.restore-speed (the interrupt plays the sound at the caller's speed); patch.preserve-r (LD A,R at 0xEE1D, 0xEE2E, 0xEE34, 0xEE82 makes noise only, but the state check compares R). Rejected: optimise.pattern-cache (never more than 49 patterns a list); patch.xor-shadow (0xC515 OR); patch.scratch-redirect, patch.attribute-shadow (nobody reads the figures back); patch.isr-deferral (the interrupt is the clock 0xAE8C and the sound).
- Design, zones 2 and 3 (simplified at B1): before a figure is drawn the hook at the plotter's head turns the plotter's own two stores into loads (0xC518 and 0xC566: LD (HL),A to LD A,(HL)), before scenery it turns them back. The plotter does all its work in its own time and writes nothing: the buffer always holds scenery only, nothing has to be undone early or put back.
- Design, zone 1 (changed at B1): the game never empties all of its buffer there (rows of old figures stay above line 48 and below line 84), so the buffer stays the original's to the byte, figures and all, and the window is made anew at each copy from the only scenery it has: the five noted waves on empty lines (three behind copied, two in front with the game's own ring), and the fixed colours. The two in front are shown as sprites too, in the game's order: they hide boat and man to the pixel as in the original, and no pattern has to be cut.
- Hooks: 0xC3DD and 0xD327 (note the picture; the first sets the stores), 0xC35A (the undo's end) and 0xF4D9 (the buffer emptied without an undo) drop the notes, the heads of the four copies 0xF505, 0xF50C, 0xF513, 0xC712 (each does the whole copy through the game's own line loop 0xF518 / 0xC717, zone 1 through its line copier 0xF553), 0xAF75 (the screen's pixels cleared), 0xD7A8 (the page between two zones), 0xAF3A and 0xAF53 (the interrupt's two ends: only a flag test unless a hook was interrupted). One-byte changes: six of 0xC179-0xC186 (the dock crew's colours, painted by the game itself beside the plotter).
- The fight with the monster (loop 0xC6CD-0xC710) has a copier of its own, 0xC712: 90 lines, the right 22 of the 30 columns (it enters 0xF553 at 0xF563); the left 8 are not renewed: clip window x 72-247 there.
- Drawn by a figure plotter but scenery, told by the return address: 0xBCAA (water surface at the start of zone 2), 0xBFC7 and 0xBFDD (the dock's ground), 0xBC52 (the waves after zone 1), 0xE883 with 0xC605 = 0 (the waves behind).
- Beam (B1): the original's copy starts at any line and takes 32,500 to 65,000 T, so it tears. The hook sends the patterns first (the half not on show), waits until the beam has left the window, changes sprites and window at 28 MHz with interrupts off, and waits out the rest of the original's time. In zone 1 only the lower six rows change: it may start until line 20 of the next picture. Never where line 248 (the frame interrupt) could come.
- Cuts the game makes inside the window (found at B1): 0xC32A = 18 while the submarine dives under the base (first line drawn), 0xC32B = 83 for the submarine in the dock, 0xD35A / 0xD386 = 88 for one jet-ski picture (0xE9B9): such a figure gets its own patterns without those lines.
- Pace: figures cost their original time because the original does all the work of drawing them; what the notes cost (about 300 T a picture) is taken off the wait after the copy. Target 1.00, minimum 0.96.
- Sprites: 16 x 16, 4 bits; two halves of 64 patterns in turn. Most at once in the recording: 85 of 100 sprites, 57 of 64 patterns. Past either (tested) the pictures drawn last are left out for that copy; the next is right. Clip window per copy: y from 56, 24, 8, 24; x from 72 in the fight.
- Hook memory: ROM code never runs, but the game reads all 16K of the ROM as random numbers (0xF4D3): hook page at slot 0, pattern page at slot 1 only while a hook runs. The interrupt handler reads 0x0400-0x04FF only (0xEE5E): those bytes are in the hook page, so interrupts stay on but for the change itself. Entry stubs at 0x7404 (300 zero bytes nobody touched in 47,568 frames). Start-up tail 0x5B00.
- Pictures: all looked at on one sheet; their figure types stand in nexclash/navy_moves.py `_KIND`: 108 records from 0x7530 to 0x975F, three of them never drawn in the recording (0x7E72, 0x906E, 0x9730).
- Default 1: every picture drawn through 0xC3DD or 0xD327 is a sprite, solid, but the waves, the water surface and the dock's ground; the two front waves are shown twice (above).
- Default 2: sky, sea, waves, sea bed, caves, bubbles (single points, 0xEC22, 0xEC84, 0xECC3), panel, dial and texts stay on the ULA.
- Default 3: the game's draw order; the two front waves cut the boat and the man.
- Default 4: one fixed colour per figure type from a table by picture address: man, diver and submarine dark white; boat cyan; mines bright magenta; jet-ski and riders yellow; mast green; sharks and octopus cyan; fish green (0x7DE6, 0x7DF8) and cyan (0x7E0A, 0x7E1C); monster red; crane red; explosions red; shots white. All are colours the game shows. Provisional.
- Default 5: figures stay as long as the original shows them: the sprites are what the last copy held and go with the next. "YOUR MISSION HAS FAILED" copies an empty buffer (0xC30D). The page between two zones ("ZONE 1 COMPLETED.", 0xD795) wipes the window on the screen itself (0xAE8D; found at B1): the sprites go after that. Texts over the window (0xB10A) stand on it.
- Hide 0xF513: the original keeps its figures +1 frames (recording): the copy itself, 290 lines long
- Hide 0xF50C: the original keeps its figures +1 frames (recording): the copy itself
- Hide 0xF505: the original keeps its figures +1 frames (recording): the copy itself
- Hide 0xC712: the original keeps its figures +1 frames (recording): the copy itself
- Hide 0xAF75: the original keeps its figures +2 frames (key G in five scenes): the screen's clearing takes them line by line; the hook clears the upper two thirds first and takes the sprites off when the window's last line is gone
- Hide 0xD7A8: the original keeps its figures +0 frames (recording): its window has just been wiped, two frames long, from the top
- See-through effect: yes: diver, submarine, shots and monster's head are ORed without a mask (0xC511 = 3 skips 0xC512 AND (IY+n)), scenery shows through them; option `Original see-through`, off: those pictures then stay in the buffer and get no sprite
- Player colour: dark white
- Player figure: frame 1153, 108,56-140,75: the man on the boat (0x79EE, drawn at 0xCBE0 after the boat), moved by the keys at 0xCB19
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour for all; the game's own ring is the same pixel but also goes to the corners. NXC option `No figure outlines`, off
- Figures of parts (engine `PARTS`; 6ca5c0e9 had black lines through them in 3,282 of 4,755 copies): the game joins them where its own mask clears nothing (flat edges at a byte's end; monster heads and left neck halves have no mask). So black stays in front only where the game clears; the rest of outline and gaps goes into sprites behind all figures: 53 pictures.
- Figure colours: by type: each picture belongs to one figure
- Attribute squares: none left: in zones 2 and 3 the colour store is a load for a figure and the crew's own painter (0xC179-0xC186) is taken out; in zone 1 the window gets the colours the game paints its rows in, not the figures' (the mast's 0xEAC2-0xEAD0 among them)
- Paint names from the start: RECOLOUR (one name a figure type above), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; new columns come from 0xD556, tiles by 0xD604).
- Controls: the game's menu has keyboard, Kempston and Sinclair: kept. The recording plays with Q, A, O, P and SPACE (codes at 0xBA74-0xBA78, read by 0xB02F), H pauses, G gives up (0xBA68).
- Smooth redesign: possible: views between two passes, since figures are sprites and the buffer is clean at every copy; a ring in Layer 2 for the sea bed would be the third step.
- Scroll: 4 pixels a pass, about 7 passes a second; sky (zone 1) shifted on the screen by 0xD496, the rest in the buffer by 0xD4F6 (0xD528 moves the colours a cell every second pass); map: a list of column numbers at (0xF4AF), columns drawn by 0xD556, tiles by 0xD604; writers of the play area in the Draws lines; nothing reads it back; Next pages 24-33 used, those above free; the interrupt is clock (0xAE8C) and sound, zones 2 and 3 wait for 7 of them (0xBE1A), zone 1 waits for nothing.
- Blitter evaluation: CPU: the window by the game's own LDI loop at 28 MHz (at most 3,240 bytes in blocks of 30, 7 times a second) and at most 57 patterns of 128 bytes a list, both inside the time of the original's copy, which is waited out anyway: no gain from DMA
- Draws 0xD3F2, 0xD43C: zone 1's pictures and their colours, into the buffer as ever, which is not shown: figures are sprites, waves are drawn again from the notes.
- Draws 0xC518, 0xC566: figures of zones 2 and 3 and their colours, sprite (the stores are loads).
- Draws 0xC398, 0xC3D3: the save-under put back, erases.
- Draws 0xF553-0xF58D: the window's copy, stays (0xF539 uses it to empty the buffer).
- Draws 0xD4B5: the sky's scroll, stays.
- Draws 0xD4EC, 0xD50C, 0xD528: the buffer's scroll, stays.
- Draws 0xD56F-0xD571, 0xD58A-0xD58C, 0xD605, 0xD642: a new column, its colours and tiles, stays.
- Draws 0xED95-0xEDC9: the sky unpacked at the start of zone 1, stays.
- Draws 0xF4E2-0xF4EB: the buffer emptied, erases.
- Draws 0xEC22-0xEC2A, 0xEC84-0xEC8C, 0xECC3: bubbles, points put in and taken out, stays.
- Draws 0xEAC2-0xEAD0: the mast's green, painted beside the plotter into zone 1's buffer, not shown: the mast is a sprite.
- Draws 0xBA25, 0xBA58: panel frame pieces, stays.
- Draws 0xBD39-0xBD42, 0xBE39-0xBE57, 0xBEA3-0xBEA6, 0xBF0E-0xBF17: rows of colours of a new stretch, stays.
- Draws 0xF069, 0xF09A, 0xF01B: the dial and the pointer of the panel, stays.
- Draws 0xAED3, 0xAF1F: the page between two zones: the window wiped on the screen, erases; elsewhere panel and frame, stays.
- Draws 0xC179-0xC186: the dock crew's colours, painted beside the plotter, taken out: the crew are sprites.
- Draws 0xAF7B-0xAF81: the screen cleared, erases.
- Draws 0xB160, 0xB17C: characters and their colours, stays.
- Event first start: menu, key 4, panel, empty window with the lives, then zone 1; figures from the first copy.
- Event menu: figures none, after the clearing at 0xAF75.
- Event room change: zones: the window wiped on the screen (0xAE8D), figures go at its end (0xD7A8).
- Event lost life: boat: man thrown and explosion (0xD155-0xD235), all sprites; then the life's number on an empty window (0xC2FC, 0xF59D).
- Event game over: "YOUR MISSION HAS FAILED" (0xC30A): figures go with 0xF513 at 0xC30D.
- Event second game: from the menu (0xB9D0).
- Event pause: key H (0xD747): the loop at 0xD753 stands still, figures stay. Key G gives up (0xBC22).
- Event box: none; texts stand on the window.
- Event pick-up: not found in part 1.
- Event level end: "ZONE N COMPLETED." on an empty window; hangar scene after zone 2.
- Event ending: submarine base, "ACCESS CODE" text (0xBEEE) over the last picture; the submarine's last copy stays under it, as in the original.
- Reads its own picture: no (no-trace trial of both plotters over the whole recording; three frames differ only in bytes just pushed on the stack).
- Settled at B1: 0xC511 = 3 is what the zone loops leave standing (0xBDC5, 0xC6F8); 0xC82F sets 0 only for the half of a neck ring that has to hide the ring behind it and 0xC83E puts 3 back. It decides the mask of the original's drawing, nothing of a solid sprite.
- Not reached: part 2 (Side B).
- Design asks: effects, see-through, outlines, colour differs, colour none
- Clean scenery: possible: the buffer holds scenery only at every copy (0x6482, 96 lines, colours at 0x7082)
- Look moment 1: build 66dd8e8a: same place; man thrown, dark white; explosion red over a cyan boat, no red square; waves and panel the same.
- Look moment 2: build 66dd8e8a: same place; man dark white on a cyan boat, two waves in front; counter 2003 just before 2028 (so do both at a new life).
- Look moment 3: build 66dd8e8a: same place; the man alone in the air in the same white; sea and waves the same.
- Look moment 4: build 66dd8e8a: same place; boat and man as at moment 2 beside a high wave; no square round any figure.
- Pace start: 20-24:4
- Pace keys: P
- Pace pass: 0xBBFF
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-23, pace 0.9804 (simulator; emulator 0.9947) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); f not judged: 2 figure(s) only crossed cells whose ink is their colour (first at frame 34 (180, 73)): one read from the cell would look the same; g not judged: 2 figure(s) on attribute cells unlike those round them, as the original has them, at every moment (first frame 325 (build frame 326), cell (1, 12)): the figure's own square, or scenery? Look; h not judged: the gaps of 8 of 10 figure(s), never told from the scenery in the sprite's place and pose (first frame 325 (build frame 326) at (163, 65)); 4 moments, pace 0.98 (simulator; emulator 0.9947); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 0.98 (simulator; emulator 0.9947); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Build (B1)
- Sites: twelve three-byte jumps and calls into stubs at 0x7404-0x74F3, six one-byte changes of colour stores; the plotter 0xC3DD's own two stores are set by the hook at every call. Hook page 24, patterns in pages 25-32, the work area of zone 1's window in page 33; sprites 0-127 by two halves of 64 patterns.
- Proof: the build in step with the original over the whole recording (47,568 frames, 4,755 copies, 4,769 passes, 46,978 interrupts at the same places, 3,928 copies with one inside the hook): every window to the pixel (scenery + the noted pictures drawn the original's way = its screen), every sprite as the original's own calls ask for it, clip window, all game memory after the pass, R over every copy with no interrupt in it, and, where no copy comes for 14 frames, that the sprites' figures still stand on the original's screen. Left out: stubs, patched bytes, zones 2 and 3's list of covered places (clean bytes now), two rows of colours below the window (the crew's).
- Unit cases: every picture both ways round in and beyond the window, the four copies, the four speeds, interrupts inside the hook, the game's cuts, scenery told from figures, a list that is too long (the rest is drawn by the game), the screen's clearing, the page between two zones. An interrupt at every instruction of the notes' and small hooks: R keeps its fetches (the first build lost them in all ten). `seams()`: no black of ours over a part's ink that the original shows, every copy: 0. Negative controls 14 of 14.
- Not in the recording: game over (0xC30A) and giving up (key G): both looked at in an emulator beside the original, no sprite left; pause; the pictures 0x7E72, 0x906E, 0x9730.

## Results
- Default 1: met: every call of the two plotters is a sprite but the 104 scenery calls; the front waves are both.
- Default 2: met: after every copy the window's own bytes hold no figure.
- Default 3: met: sprites in the order of the calls, front waves between.
- Default 4: met: palette offset by the picture's address, fixed in the build (hook tables), compared at every copy.
- Default 5: met: sprites change with the copy that changes the original's picture; the screen's clearing takes them off with the window's last line.
- Visible colour: 27,586 cells under figure pixels checked, 0 hold a figure colour; the original coloured 12,751 of them.

## Pacing measurement
- The original's copies take 40,770 T (0xF505), 64,480 T (0xF50C) and 53,890 T (0xC712) in an emulated Next at 3.5 MHz, 54 / 90 x 601 T and 90 x 491 T without memory waits. The hook waits out 36,620, 59,290, 71,160 (0xF513) and 49,040 T less what the notes took.
- Emulated Next, original beside build, same keys, time of the same passes: zone 1 0.998 (242 passes), zone 2 1.003 (64), dock 1.004 (67), zone 3 1.003 (66), monster 0.996 (56), base 1.000 (72); as many interrupts taken.
- The change of sprites and window lasts 23 to 49 lines and ends at least 10 lines before the beam is back at the window's first line, in all 580 changes logged there; never over line 248.

## Lessons
- [local: this maker's records hold no mask] failed: the first sheet read each line as picture and mask
- [local: the whole recording asked before the design] worked: one log at both plotters gave all pictures, colours, places and callers; the first 15,000 frames hold only half of them
- [local: this game has two copiers of one window] failed: the design first knew three heads of the copy; the monster fight has its own, 0xC712
- [local: R read, corrected and written back in five instructions] failed (B2): "interrupts stay on" cost an interrupt's fetches when it fell between; one routine (rfix), begun again by the handler's hook. Interrupts held off instead (88 T; the signal lasts 32) lost one in 30 seconds: seen in the emulator's gap line
- [kb lesson.save-under-undone-before-the-copy] worked: a plotter's stores set at each call, loads for a figure, stores for scenery: no undo, no time to give back
- [local: a buffer the game never empties wholly] failed: the same way in zone 1 left the buffer without the rows of old figures the original keeps; every state check meets it. Leaving that buffer alone and making the window from the noted scenery was less code
- [kb lesson.mmu-slot-0-with-interrupts] worked: the ROM bytes the interrupt handler reads are carried in the hook page, so interrupts stay on inside every hook
- [kb lesson.ld-a-i-simulator-int-active] failed: one unit case in 70 came back with interrupts off, for some wait times only; the simulator's own interrupt window upsets LD A,I
- [local: the design took a frame painter for a wipe] failed: 0xB9A5 was in the plan as "the window emptied"; it draws the frame's two sides: read what a hide place writes, not only that it writes
- [kb lesson.other-screen-writers-hide-figures] failed: the plan said the zone pages copy an empty buffer; they wipe the window on the screen without a copy, and boat and mast stood over "ZONE 1 COMPLETED." for 200 frames. The replay compared at copies only; it now also looks when no copy comes for a while
- [local: figure colours painted beside the plotter] failed: the design called 0xEAC2 "the sea turned red at a hit"; it is the mast's own green, and 0xC179 the dock crew's cyan. Compare every cell's colours with the same window without figures
- [kb lesson.outline-round-the-whole-figure] failed (B2, by the tester): an outline for each picture
- [kb lesson.model-shares-the-hooks-source] failed (B2): the verifier used the same outline; it asks the original's screen now
- [local: cuts the game sets for single figures] failed: three operands (0xC32A, 0xC32B, 0xD35A) cut single figures inside the window; the design had one clip window. Log the clip variables with every call
- [local: the original's mask has slips at byte edges] worked: the ring made again byte by byte as the game's code does it gave the original's screen to the pixel: no tolerance needed

## Friction
- reuse: [none: the screen copier matches army_moves' by code; read its notes at stage 1]
- retries: [none: no counted attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: a probe]
- scratch: [none: dropped]

## Technique use
- patch.display-atomic-switch: used (sprites and window in one go out of the beam)
- patch.pace-limiter: used (asm/lib/hlib_pace.asm: windows, debt, hold / resume)
- patch.preserve-r: used (every hook gives R back as the original leaves it; unit cases and every copy without an interrupt compare it)
- patch.restore-speed: used (the caller's speed after the copy and inside the interrupt handler)

## Lesson use
- lesson.nop-stores-keep-timing: used
- lesson.save-under-undone-before-the-copy: corrected: the stores as loads need no undo
- lesson.mmu-slot-0-with-interrupts: used
- lesson.other-screen-writers-hide-figures: used

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design).
- 2026-12-23 stage B1 (sites, hooks, engine, verifier).
