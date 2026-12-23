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
- Scrolling picture: yes, horizontal. Boat stage (measured in the simulator): the sky and mountain rows move 4 pixels a picture update; the sea rows did not give one clean step. Underwater: the buffer is shifted by RLD (4 pixels) at 0xD4F6 and by a byte (8 pixels) LDIR on alternate passes for another layer (read in code). About 7 updates a second (118 passes of 0xF505 in 900 frames).
- Open call 45128 -> 45103 (0xB048 -> 0xB02F): none. role unknown (read the code), 904666 pixel / 60 attribute bytes; nearest code run: 1 bytes away at 45127 (0xB047). Disposition: fallback: it goes to the key test 0xB02F (0xB045 BIT n,(HL) / RET on the key bytes at 0xFF6C): draws nothing, no hook touches it or any byte it reads
- Open call 53193 -> 45103 (0xCFC9 -> 0xB02F): none. role unknown (read the code), 904666 pixel / 60 attribute bytes; nearest code run: 6 bytes away at 53187 (0xCFC3). Disposition: fallback: it goes to the key test 0xB02F (0xB045 BIT n,(HL) / RET on the key bytes at 0xFF6C): draws nothing, no hook touches it or any byte it reads
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: back buffer 0x6A80-0x71FF (30 bytes a line); 0xF553 (LDI run of 30) copies it to the screen through row lists from 0xF505 (lists at 0xB60B-0xB70B).
- observed: writers into the buffer: 0xD327 (999,483 bytes; header bytes, x halved by SRA E, a height below 96 test: the figure plotter), 0xD4F6 (460,315; underwater scroll, RLD down the buffer, plus LDIR), 0xF52A (215,066; clears/shifts), 0xC363 (113,661). 0xD49D writes 48 rows straight to the screen.
- observed: IM 2, I = 0xFE, handler at 0xAF3A via 0xFDFD; LD A,R is used for random numbers (0xEE1D-0xEE34); 81 bytes of code are patched by the game (0xAEFA-0xAF25, 0xB045, 0xB167). Free RAM slots 3 and 4 for a hook.
- observed (simulated): from the menu, key 4 (PLAY) starts the boat stage with 08 lives; the recording shows both stages.
- inferred: 0xF505 is once a picture (the pass address); the player is the commando on the boat, drawn by 0xD327; the figures are white / cyan ink by stage.
- settled at A1: keys, figures by routine and the scroll (Patch plan). unknown: part 2.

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
- Record of a picture (HL at both plotters): height (bits 0-5; bit 7 = turned round now), width in bytes, then width x height bytes, no mask. 0xD45E turns a picture round in place and flips bit 7. Place: at 0xC3DD D = x in steps of 2 pixels, E = line, both signed: screen x = 8 + 2 x D, y = 8 + E. At 0xD327 E = x in steps of 4, D = line: x = 8 + 4 x E, y = 8 + D. Checked on the screen: the picture stands at that place to the pixel in 17 of 27 looks, the rest were covered or a pass further on.
- Mask: the game makes it while drawing: every line pixel spread by one pixel each way (0xC604; off when 0xC605 is 0), so figures have a black ring but are open inside; the code slips at byte edges (a few ring pixels missing: nexclash/navy_moves.py ring() repeats them). The diver, the small submarine, the player's shots and the monster's head are drawn without it, plain OR (0xC511 = 3): see-through.
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0xF553 LDI writes the shown screen; sprites and window change in one go with the beam outside); patch.pace-limiter (the copy at 28 MHz, the rest of its time waited out); patch.restore-speed (the caller's speed given back; the interrupt plays the sound at it). Rejected: optimise.pattern-cache (never more than 49 patterns a list: sent every time into the half not on show); patch.xor-overlay-keep-ula and patch.xor-shadow (0xC515 OR, no XOR); patch.scratch-redirect (the stores become loads, the buffer stays clean); patch.attribute-shadow (nobody reads a figure's colours: no-trace trial); patch.isr-deferral (the interrupt must run on time: it is the clock 0xAE8C and the sound). Chosen at B1: patch.preserve-r (0xEE1D, 0xEE2E, 0xEE34, 0xEE82 LD A,R make sound noise only, but the state check compares R).
- Design, zones 2 and 3 (simplified at B1): before a figure is drawn the hook at the plotter's head turns the plotter's own two stores into loads (0xC518 and 0xC566: LD (HL),A to LD A,(HL)), before scenery it turns them back. The plotter does all its work in its own time and writes nothing: the buffer always holds scenery only, nothing has to be undone early or put back.
- Design, zone 1 (changed at B1): the game never empties all of its buffer there (rows of old figures stay above line 48 and below line 84), so the buffer stays the original's to the byte, figures and all, and the window is made anew at each copy from the only scenery it has: the five noted waves on empty lines (three behind copied, two in front with the game's own ring), and the fixed colours. The two in front are shown as sprites too, in the game's order: they hide boat and man to the pixel as in the original, and no pattern has to be cut.
- Hooks: 0xC3DD and 0xD327 (note the picture; the first sets the stores), 0xC35A (the undo's end) and 0xF4D9 (the buffer emptied without an undo) drop the notes, the heads of the four copies 0xF505, 0xF50C, 0xF513, 0xC712 (each does the whole copy through the game's own line loop 0xF518 / 0xC717, zone 1 through its line copier 0xF553), 0xAF75 (the screen's pixels cleared), 0xD7A8 (the page between two zones), 0xAF3A and 0xAF53 (the interrupt's two ends: only a flag test unless a hook was interrupted). One-byte changes: six of 0xC179-0xC186 (the dock crew's colours, painted by the game itself beside the plotter).
- The fight with the monster (loop 0xC6CD-0xC710, a quarter of the recording) has a copier of its own, 0xC712: 90 lines, only the right 22 of the 30 columns (it enters 0xF553 at 0xF563). What stands in the left 8 columns is not renewed there: clip window x 72-247 in this loop.
- Drawn by a figure plotter but scenery, told by the return address: 0xBCAA (water surface at the start of zone 2), 0xBFC7 and 0xBFDD (the dock's ground), 0xBC52 (the waves after zone 1), 0xE883 with 0xC605 = 0 (the waves behind).
- Beam (built at once, B1): the original's copy starts at any screen line and takes 32,500 to 65,000 T, so it tears. The hook sends the patterns first (the half not on show), waits until the beam has left the window, then changes sprites and window at 28 MHz with interrupts off, and waits out the rest of the original's time. In zone 1 only the lower six rows change, so the change may start until line 20 of the next picture. It never starts where line 248 (the frame interrupt) could come.
- Cuts the game makes inside the window (found at B1): 0xC32A = 18 while the submarine dives under the base (first line drawn), 0xC32B = 83 for the submarine in the dock, 0xD35A / 0xD386 = 88 for one jet-ski picture (0xE9B9): such a figure gets its own patterns without those lines.
- Pace: figures cost their original time because the original does all the work of drawing them; what the notes cost (about 300 T a picture) is taken off the wait after the copy. Target 1.00, minimum 0.96.
- Sprites: 16 x 16, 4 bits: at most 63 with the front waves, 49 patterns; two halves of 64 patterns in turn. Clip window per copy: y from 56, 24, 8, 24; x from 72 in the fight.
- Hook memory: ROM code never runs (IM 2 from the start), but the game reads all 16K of the ROM as random numbers (0xF4D3), so the hook page is at slot 0 and a pattern page at slot 1 only while a hook runs. The interrupt handler reads 0x0400-0x04FF only (0xEE5E): those bytes are in the hook page, so interrupts stay on in every hook but for the change itself. Entry stubs at 0x7404 (300 zero bytes nobody touched in 47,568 frames). Start-up tail 0x5B00. Every hook that needs a stack uses its own.
- Nearest finished game: Army Moves and Game Over share the copier and the plotter's kind (same makers), but show their figures on Layer 2; here sprites. The save-under order is Heartland's (lesson above).
- Pictures: all 105 looked at on one sheet: 0x7530-0x77BE waves, 0x7898-0x7AF8 boat and man, 0x7B2A-0x7C88 man thrown, 0x7C9A / 0x7CAC mines, 0x7CBE-0x7D84 jet-ski and riders, 0x7DE6-0x7E1C fish, 0x7E2E-0x7FEE shark in three parts, 0x8068-0x8202 and 0x8E0C-0x8F50 diver, 0x82B8-0x8348 crane, 0x8386 submarine, 0x8418-0x86A2 octopus, 0x86EC-0x89EA monster (head, neck rings), 0x8AB0-0x8B94 mast in the sea, 0x8BD6-0x8DAA and 0x8FF2-0x9194 explosions and splash, 0x91F6-0x9214 and 0x9610-0x9758 shots and bubbles, 0x921E-0x9452 octopus holding the submarine, 0x956C / 0x95FE hangar man.
- Default 1: every picture drawn through 0xC3DD or 0xD327 is a sprite, solid, but the waves, the water surface and the dock's ground; the two front waves are shown twice (above).
- Default 2: sky, sea, waves, sea bed, caves, bubbles (single points, 0xEC22, 0xEC84, 0xECC3), panel, dial and texts stay on the ULA.
- Default 3: the game's draw order; the two front waves cut the boat and the man.
- Default 4: one fixed colour per figure type from a table by picture address: man, diver and submarine dark white; boat cyan; mines bright magenta; jet-ski and riders yellow; mast green; sharks and octopus cyan; fish green (0x7DE6, 0x7DF8) and cyan (0x7E0A, 0x7E1C); monster red; crane red; explosions red; shots white. All are colours the game shows. Provisional.
- Default 5: figures stay as long as the original shows them: the sprites are what the last copy held, so they come and go with it. "YOUR MISSION HAS FAILED" and the lives page copy an empty buffer (0xC30D, 0xC6A9): the sprites go with that copy. The page between two zones ("ZONE 1 COMPLETED.", 0xD795) does not (found at B1): it wipes the window on the screen itself (0xAE8D), so the sprites go after that. Texts printed over the window (0xB10A) stand on it.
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
- Figure colours: by type: each picture belongs to one figure
- Attribute squares: none left: in zones 2 and 3 the colour store is a load for a figure and the crew's own painter (0xC179-0xC186) is taken out; in zone 1 the window gets the colours the game paints its rows in, not the figures' (the mast's 0xEAC2-0xEAD0 among them)
- Paint names from the start: RECOLOUR (one name a figure type above), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; new columns come from 0xD556, tiles by 0xD604).
- Controls: the game's menu has keyboard, Kempston and Sinclair: kept. The recording plays with Q, A, O, P and SPACE (codes at 0xBA74-0xBA78, read by 0xB02F), H pauses, G gives up (0xBA68).
- Smooth redesign: possible: views between two passes, since figures are sprites and the buffer is clean at every copy; a ring in Layer 2 for the sea bed would be the third step.
- Scroll: 4 pixels a pass, about 7 passes a second; sky (zone 1) shifted on the screen by 0xD496, the rest in the buffer by 0xD4F6 (0xD528 moves the colours a cell every second pass); map: a list of column numbers at (0xF4AF), columns drawn by 0xD556, tiles by 0xD604; writers of the play area in the Draws lines; nothing reads it back; Next pages 24-31 used, those above free; the interrupt is clock (0xAE8C) and sound, zones 2 and 3 wait for 7 of them (0xBE1A), zone 1 waits for nothing.
- Blitter evaluation: CPU: the window by the game's own LDI loop at 28 MHz (at most 3,240 bytes in blocks of 30, 7 times a second) and at most 49 patterns of 128 bytes a list, both inside the time of the original's copy, which is waited out anyway: no gain from DMA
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
- Event game over: "YOUR MISSION HAS FAILED" (0xC30A): figures go with 0xF513 at 0xC30D; only behind a turned decision.
- Event second game: from the menu (0xB9D0).
- Event pause: key H (0xD747): the loop at 0xD753 stands still, figures stay. Key G gives up (0xBC22).
- Event box: none; texts stand on the window.
- Event pick-up: not found in part 1.
- Event level end: "ZONE N COMPLETED." on an empty window; hangar scene after zone 2.
- Event ending: submarine base, "ACCESS CODE" text (0xBEEE) over the last picture; the submarine's last copy stays under it, as in the original.
- Reads its own picture: no (no-trace trial of both plotters over the whole recording; three frames differ only in bytes just pushed on the stack).
- Settled at B1: 0xC511 = 3 is what the zone loops leave standing (0xBDC5, 0xC6F8); 0xC82F sets 0 only for the half of a neck ring that has to hide the ring behind it and 0xC83E puts 3 back. It decides the mask of the original's drawing, nothing of a solid sprite.
- Not reached: game over in real play, part 2 (Side B).
- Design asks: effects, see-through, outlines, colour differs, colour none
- Clean scenery: possible: the buffer holds scenery only at every copy (0x6482, 96 lines, colours at 0x7082)
- Pace start: 20-24:4
- Pace keys: P
- Pace pass: 0xBBFF
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Build (B1)
- Sites: twelve three-byte jumps and calls into stubs at 0x7404-0x74F3, six one-byte changes of colour stores; the plotter 0xC3DD's own two stores are set by the hook at every call. Hook page 24 (code to 0x0AF0, ROM bytes 0x0400-0x04FF, tables to 0x1DE6), patterns in pages 25-31, the work area of zone 1's window in the second half of page 31; sprites 0-127 by two halves of 64 patterns.
- Proof: the build in step with the original over the whole recording (47,568 frames, 4,755 copies, 4,769 passes, the original's 46,978 interrupts at the same places, 3,928 copies with one inside the hook): every window to the pixel (scenery + the noted pictures drawn the original's way = the original's screen, so every note has its true place), every sprite equal to what the original's own calls ask for, clip window, all game memory after the pass (zone 1's buffer with its figures too), R over every copy no interrupt fell into, and, where no copy comes for 14 frames, that the figures the sprites show still stand on the original's screen. Differences allowed: the stubs, the patched bytes, zones 2 and 3's list of covered places (it saves clean bytes now), two rows of colours below the window (the crew's).
- Unit cases: every picture both ways round in and beyond the window, the four copies, the four speeds, interrupts inside the hook, the game's cuts, scenery told from figures, a list that is too long (the rest is drawn by the game), the screen's clearing, the page between two zones. Negative controls 11 of 11.
- Not reached in the recording: game over (0xC30A: the buffer emptied at 0xF4D9 and copied: unit case), pause, 5 pictures (0x7E72, 0x906E, 0x9730 never drawn).

## Results
- Default 1: met: every call of the two plotters is a sprite but the 104 scenery calls told by their return address; the front waves are both.
- Default 2: met: after every copy of zones 2 and 3 the window's own bytes hold no figure (compared with the same window after the game's undo); zone 1's window is made of waves and the game's row colours only.
- Default 3: met: sprites in the order of the calls, front waves between.
- Default 4: met: palette offset by the picture's address, fixed in the build (hook tables), compared at every copy.
- Default 5: met: sprites change with the copy that changes the original's picture; the screen's clearing takes them off with the window's last line.
- Visible colour: 27,586 cells under figure pixels checked, 0 hold a figure colour; the original coloured 12,751 of them.

## Pacing measurement
- The original's copies take 40,770 T (0xF505), 64,480 T (0xF50C) and 53,890 T (0xC712) in an emulated Next at 3.5 MHz, 54 / 90 x 601 T and 90 x 491 T without memory waits. The hook waits out 36,620, 59,290, 71,160 (0xF513) and 49,040 T less what the notes took.
- Emulated Next, original beside build, same keys, time of the same passes: zone 1 0.998 (242 passes), zone 2 1.003 (64), dock 1.004 (67), zone 3 1.003 (66), monster 0.996 (56), base 1.000 (72); as many interrupts taken.
- The change of sprites and window lasts 23 to 49 lines and ends at least 10 lines before the beam is back at the window's first line, in all 580 changes logged there; never over line 248.

## Lessons
- [local: masks were looked for in the picture data] failed: the first sheet read each line as picture and mask and showed torn figures; the data has no mask, the game makes it while drawing; seen at once on the sheet, cost minutes
- [local: the whole recording and every picture asked before the design] worked: one log at both plotters gave all 105 pictures, their colours, places and callers, and showed that the first 15,000 frames the survey used hold only the first half of the figures

- [local: a second copier] failed: the design first knew three heads of the window copy; counting undo calls without a copy before them (1,153) showed the monster fight's own copier 0xC712; cost minutes, would have left its figures without sprites

- [kb lesson.nop-stores-keep-timing] worked: a plotter's stores set at each call, loads for a figure, stores for scenery: simpler than the design's undo before the copy, no time to give back
- [local: a buffer the game never empties wholly] failed: the same way in zone 1 left the buffer without the rows of old figures the original keeps; nothing shows it on the screen, but every state check meets it (0x6A35, 0x6FAB, 0x7132). Leaving that buffer alone and making the window from the noted scenery was less code than putting figures back
- [kb lesson.mmu-slot-0-with-interrupts] worked: the ROM bytes the interrupt handler reads are carried in the hook page, so interrupts stay on inside every hook
- [kb lesson.ld-a-i-simulator-int-active] failed: one unit case in 70 came back with interrupts off, for some wait times only; 20 minutes; the simulator's own interrupt window upsets LD A,I in a machine whose interrupts the test gives
- [local: the design took a frame painter for a wipe] failed: 0xB9A5 was in the plan as "the window emptied"; it draws the frame's two sides. A unit case that compared both screens after it showed it at once; read what a hide place writes, not only that it writes there
- [kb lesson.other-screen-writers-hide-figures] failed: the plan said the zone pages copy an empty buffer; they wipe the window on the screen without a copy, and boat and mast stood over "ZONE 1 COMPLETED." for 200 frames. The replay in step did not see it: it compared at copies only. Found by looking at the emulator's frames over a room change; the replay now also looks whenever no copy comes for a while
- [local: figure colours painted beside the plotter] failed: the design called 0xEAC2 "the sea turned red at a hit"; it is the mast's own green, and 0xC179 the dock crew's cyan. Compare the colours of every cell after a copy with the same window without figures
- [local: cuts the game sets for single figures] failed: three operands (0xC32A, 0xC32B, 0xD35A) cut single figures inside the window; the design had one clip window. Log the plotters' clip variables with every call
- [local: the original's mask has slips at byte edges] worked: the ring made again byte by byte as the game's code does it gave the original's screen to the pixel, so the comparison needs no tolerance and a figure one pixel off would fail

## Friction
- reuse: [none: the screen copier matches army_moves' by code; read its notes at stage 1]
- retries: [none: no counted attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: a short simulator run to start play and measure the scroll step]
- scratch: [none: probes dropped]

## Technique use
- patch.display-atomic-switch: used (sprites and window in one go out of the beam)
- patch.pace-limiter: used (asm/lib/hlib_pace.asm: windows, debt, hold / resume)
- patch.preserve-r: used (every hook gives R back as the original leaves it; unit cases and every copy without an interrupt compare it)
- patch.restore-speed: used (the caller's speed after the copy and inside the interrupt handler)

## Lesson use
- lesson.nop-stores-keep-timing: used
- lesson.save-under-undone-before-the-copy: read, not used (the stores as loads need no undo)
- lesson.mmu-slot-0-with-interrupts: used
- lesson.other-screen-writers-hide-figures: used

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: save-under undone before the copy, figures as sprites, front waves cut the boat).
- 2026-12-23 stage B1 (sites, hooks, engine, verifier; the design simplified: stores as loads).
