# Navy Moves (48K, horizontally scrolling action game, part 1 of 2)

## Next session
Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: Navy Moves (Side A tape state).z80 sha256 b8bdafa91da6, navy_moves.rzx sha256 4d94f6831e11, 15001 frames surveyed. Start with: `python tools/runner.py -d FOLDER next` (stage A1).

## Snapshot and start (0b)
48K; PC 65021 (0xFDFD); IM 2, DI, I = 0xFE; up to 18 bytes below the interrupted SP; border 0. Plain: Navy Moves (Side A tape state).nex: tail at 0x5B00 (converter default, checked safe); simulated boot: OK (registers, RAM, ROM view, paging). The user tests it on the Next with the stage-1 question.
- Recording proof: 98/154 chunks of Navy Moves (Side A tape state).z80 in the recording's start RAM (64%; needs 64): proved, the recording holds the file to process

## Suitability and coverage (stage 0)
Moving figures: yes: the commando on a boat, jumping frogmen, and underwater a diver with sharks and fish. GATE: CHECK, 2 CALL sites not reached.
- File to process: the folder's tape "(Side A).tzx" (MD5 c7eb0139911186f0242ccb926cda6b66, the listed file), loaded on a simulated 48K; the snapshot is that loaded state (waits at the menu).
- Recording: a person's, [RZX navy_load1] (part 1, 47,568 frames, recorded in 128K mode); the survey covers the first 15,000 (boat stage then underwater, real play). Side B is part 2, a separate load ([RZX navy_load2], not surveyed).
- Clash: clear (12.1% of frames).
- Scrolling picture: yes, horizontal. Boat stage (measured in the simulator): the sky and mountain rows move 4 pixels a picture update; the sea rows did not give one clean step. Underwater: the buffer is shifted by RLD (4 pixels) at 0xD4F6 and by a byte (8 pixels) LDIR on alternate passes for another layer (read in code). About 7 updates a second (118 passes of 0xF505 in 900 frames).
- Open call 45128 -> 45103 (0xB048 -> 0xB02F): none. role unknown (read the code), 904666 pixel / 60 attribute bytes; nearest code run: 1 bytes away at 45127 (0xB047). Disposition: not yet (stage B1)
- Open call 53193 -> 45103 (0xCFC9 -> 0xB02F): none. role unknown (read the code), 904666 pixel / 60 attribute bytes; nearest code run: 6 bytes away at 53187 (0xCFC3). Disposition: not yet (stage B1)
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
- Structure (read at A1): the window is 240 x 96 (x 8-247, y 8-103), made in a buffer 0x6A82-0x7081 (32 bytes a line) with colours at 0x7082-0x71FF and copied by 0xF553 through line lists: 0xF513 all, 0xF50C 90 entries, 0xF505 the lower half, 0xC712 the monster fight. About 7 pictures a second.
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
- Mask: the game makes it while drawing: every line pixel spread by one pixel each way (0xC604; off when 0xC605 is 0), so figures have a black ring but are open inside. The diver, the small submarine, the player's shots and the monster's head are drawn without it, plain OR (0xC511 = 3): see-through.
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0xF553 LDI writes the shown screen; the sprites change in one burst with the copy); optimise.pattern-cache (sprite.working_set_fits true: at most 52 patterns in a pass, 353 for all 105 pictures); patch.restore-speed (hooks at 28 MHz, the caller's speed given back; the interrupt plays sound). Rejected: patch.xor-overlay-keep-ula and patch.xor-shadow (0xC515 OR, no XOR); patch.scratch-redirect (the game's own save-under already gives the clean picture); patch.attribute-shadow (nobody reads a figure's colours: no-trace trial); patch.isr-deferral (the interrupt must run on time: it is the clock 0xAE8C and the sound); patch.preserve-r (0xEE1D, 0xEE2E, 0xEE34, 0xEE82 LD A,R make sound noise only).
- Design, zones 2 and 3: nothing is left out. At the copy the hook first runs the game's own 0xC363, so the buffer holds the clean picture, then the copy. The game's own call of 0xC363 after it finds an empty list and returns. Same work in another order: memory, time and R stay the original's (lesson.save-under-undone-before-the-copy). The sprites come from the calls noted at 0xC3DD.
- Design, zone 1: 0xD327 has no save-under. For a figure (not a wave) the hook keeps the buffer cells under it, lets the original draw, and puts them back at 28 MHz (at most 7 x 32 bytes and their colours). The waves stay as the game draws them. The two waves in front of the boat (drawn from 0xE85E, after it) hide it: their spread shape is cut out of the patterns of boat and man, which are sent every pass anyway.
- Hooks: 0xC3DD (7E E6 3F) note HL, DE, 0xC511, 0xC565, go on; 0xD327 (7E E6 7F) note, keep, run, put back; the heads of the four copies 0xF505 (21 0B B7), 0xF50C (21 7B B6), 0xF513 (21 33 B6) and 0xC712 (21 7B B6), with 0xC363 first when the list is not empty; their ends 0xF529 and 0xC72D (C9) show; 0xAF3A (F5 C5 D5, interrupt) and 0xAF53 (FD E1 DD E1): 3.5 MHz inside, the caller's speed after. 0xF539 uses the copier 0xF553 to empty the buffer: no hook there. 0xF518 is inside the line loop: no hook there either. Seven times in the recording a picture is copied with figures already in the list from before (0xBD83, then 0xBDD6): the notes are kept until the game's own call of 0xC363, not until the copy.
- The fight with the monster (loop 0xC6CD-0xC710, a quarter of the recording) has a copier of its own, 0xC712: 90 lines, only the right 22 of the 30 columns (it enters 0xF553 at 0xF563). What stands in the left 8 columns is not renewed there: clip window x 72-247 in this loop.
- Notes that are not figures: 0xBCAA (water surface at the start of zone 2), 0xBFC7 and 0xBFDD (ground of the crane scene) are drawn once with the list emptied after them (0xC35A): they stay. They are told by the return address.
- Beam: the copy starts at any screen line (39 of 60 inside the picture) and takes 30,000 to 59,000 T, so the original tears. First build: copy as it is, sprites at its end (0xF529). Second step: the copy at 28 MHz takes about 33 lines; started below line 104 it ends before line 8, and sprites and picture change together. In zones 2 and 3 the wait at 0xBE1A takes up the difference; in zone 1 the time won is waited out.
- Pace: figures cost their original time because the original draws them. The hooks' own work (notes, cutting, at most 52 patterns of 128 bytes = about 7,000 T at 28 MHz) is under 1 % of a pass (about 490,000 T). Target 1.00, minimum 0.96.
- Sprites: 16 x 16, 4 bits: at most 40 without the waves in the frames seen (explosion of the boat), 128 pattern slots, two sets in turn (104). Clip window x 8-247, y 8-103.
- Hook memory: ROM code never runs (IM 2 from the start), but the game reads ROM bytes as noise, so the ROM view stays; a Next page is mapped at slot 0 only while a hook runs with interrupts off. Entry stubs in 0x7404-0x752F (300 zero bytes nobody touched in 47,568 frames; next best 0x9762-0x9857). Start-up tail 0x5B00. Stack 0xFFE8-0xFFFE: only 22 bytes: every hook uses its own stack.
- Nearest finished game: Army Moves and Game Over share the copier and the plotter's kind (same makers), but show their figures on Layer 2; here sprites. The save-under order is Heartland's (lesson above).
- Pictures: all 105 looked at on one sheet: 0x7530-0x77BE waves, 0x7898-0x7AF8 boat and man, 0x7B2A-0x7C88 man thrown, 0x7C9A / 0x7CAC mines, 0x7CBE-0x7D84 jet-ski and riders, 0x7DE6-0x7E1C fish, 0x7E2E-0x7FEE shark in three parts, 0x8068-0x8202 and 0x8E0C-0x8F50 diver, 0x82B8-0x8348 crane, 0x8386 submarine, 0x8418-0x86A2 octopus, 0x86EC-0x89EA monster (head, neck rings), 0x8AB0-0x8B94 mast in the sea, 0x8BD6-0x8DAA and 0x8FF2-0x9194 explosions and splash, 0x91F6-0x9214 and 0x9610-0x9758 shots and bubbles, 0x921E-0x9452 octopus holding the submarine, 0x956C / 0x95FE hangar man.
- Default 1: every picture drawn through 0xC3DD or 0xD327 is a sprite, solid, but the waves, the water surface and the crane scene's ground.
- Default 2: sky, sea, waves, sea bed, caves, bubbles (single points, 0xEC22, 0xEC84, 0xECC3), panel, dial and texts stay on the ULA.
- Default 3: the game's draw order; the two front waves cut the boat and the man.
- Default 4: one fixed colour per figure type from a table by picture address: man, diver and submarine dark white; boat cyan; mines bright magenta; jet-ski and riders yellow; mast green; sharks and octopus cyan; fish green (0x7DE6, 0x7DF8) and cyan (0x7E0A, 0x7E1C); monster red; crane red; explosions red; shots white. All are colours the game shows. Provisional.
- Default 5: figures stay as long as the original shows them: the sprites are what the last copy held, so they come and go with it. The zone pages ("ZONE 1 COMPLETED.") and "YOUR MISSION HAS FAILED" copy an empty buffer (0xC30A-0xC30D, 0xC6A9): the sprites go with that copy. Texts printed over the window (0xB10A) stand on it.
- Hide 0xF529: the original keeps its figures +1 frames (recording)
- Hide 0xC72D: the original keeps its figures +1 frames (recording)
- Hide 0xB9A5: the original keeps its figures +0 frames (recording): the window emptied for the menu page without a copy
- Hide 0xAF7B: not reached with a figure on show: the whole screen cleared for the menu; sprites off there too
- See-through effect: yes: diver, submarine, shots and monster's head are ORed without a mask (0xC511 = 3 skips 0xC512 AND (IY+n)), scenery shows through them; option `Original see-through`, off: those pictures then stay in the buffer and get no sprite
- Player colour: dark white
- Player figure: frame 1153, 108,56-140,75: the man on the boat (0x79EE, drawn at 0xCBE0 after the boat), moved by the keys at 0xCB19
- Figure outline: shape: 1 pixel, up / down / left / right, black, one colour for all; the game's own ring is the same pixel but also goes to the corners. NXC option `No figure outlines`, off
- Figure colours: by type: each picture belongs to one figure
- Attribute squares: none left: the colours the plotters paint go back with 0xC363 (zones 2, 3) or with the kept cells (zone 1)
- Paint names from the start: RECOLOUR (one name a figure type above), COLOURS, colour_identity, scenery_map (scenerypaint.ula_map; new columns come from 0xD556, tiles by 0xD604).
- Controls: the game's menu has keyboard, Kempston and Sinclair: kept. Keyboard Q, A, O, P and CAPS SHIFT (codes at 0xBA74-0xBA78, read by 0xB02F; the two open calls go to this key test, no drawing).
- Smooth redesign: scrolls 4 pixels a pass, about 7 passes a second; sky (zone 1) shifted on the screen by 0xD496, the rest in the buffer by 0xD4F6 (0xD528 moves the colours a cell every second pass); map as a list of column numbers at (0xF4AF), columns drawn by 0xD556, tiles by 0xD604; writers of the play area as listed below. Looks possible: views between two passes, since figures are sprites and the buffer is clean at every copy; a ring in Layer 2 for the sea bed would be the third step.
- Blitter evaluation: not used because patterns are sent only when a picture changes (at most 52 x 128 bytes in a pass of 490,000 T); the window copy of 30 bytes a line may go by DDMA in the second step (docs/DDMA.md).
- Draws 0xD3F2, 0xD43C: figures of zone 1, sprite; waves, stays. Their colours too.
- Draws 0xC518, 0xC566: figures of zones 2 and 3 and their colours, sprite.
- Draws 0xC398, 0xC3D3: the save-under put back, erases.
- Draws 0xF553-0xF58D: the window's copy, stays (0xF539 uses it to empty the buffer).
- Draws 0xD4B5: the sky's scroll, stays.
- Draws 0xD4EC, 0xD50C, 0xD528: the buffer's scroll, stays.
- Draws 0xD56F-0xD571, 0xD58A-0xD58C, 0xD605, 0xD642: a new column, its colours and tiles, stays.
- Draws 0xED95-0xEDC9: the sky unpacked at the start of zone 1, stays.
- Draws 0xF4E2-0xF4EB: the buffer emptied, erases.
- Draws 0xEC22-0xEC2A, 0xEC84-0xEC8C, 0xECC3: bubbles, points put in and taken out, stays.
- Draws 0xEAC2-0xEAD0: the row of colours of the sea turned red at a hit, stays.
- Draws 0xBA25, 0xBA58: panel frame pieces, stays.
- Draws 0xBD39-0xBD42, 0xBE39-0xBE57, 0xBEA3-0xBEA6, 0xBF0E-0xBF17, 0xC179-0xC186: rows of colours of a new stretch, stays.
- Draws 0xF069, 0xF09A, 0xF01B: the dial and the pointer of the panel, stays.
- Draws 0xAED3, 0xAF1F, 0xB9A2: panel and frame, stays.
- Draws 0xAF7B-0xAF81, 0xB9C5: screen or window cleared, erases.
- Draws 0xB160, 0xB17C: characters and their colours, stays.
- Event first start: menu, key 4, panel, empty window with the lives, then zone 1; figures from the first copy.
- Event menu: figures none, after 0xAF7B and 0xB9A5.
- Event room change: zones: figures go with the copy of the empty buffer.
- Event lost life: boat: man thrown and explosion (0xD155-0xD235), all sprites; then the life's number on an empty window (0xC2FC, 0xF59D).
- Event game over: "YOUR MISSION HAS FAILED" (0xC30A): figures go with 0xF513 at 0xC30D; only behind a turned decision.
- Event second game: from the menu (0xB9D0).
- Event pause: key H (0xD747): the loop at 0xD753 stands still, figures stay. Key 6 gives up (0xBC22).
- Event box: none; texts stand on the window.
- Event pick-up: not found in part 1.
- Event level end: "ZONE N COMPLETED." on an empty window; hangar scene after zone 2.
- Event ending: submarine base, "ACCESS CODE" text (0xBEEE) over the last picture; the submarine's last copy stays under it, as in the original.
- Reads its own picture: no (no-trace trial of both plotters over the whole recording; three frames differ only in bytes just pushed on the stack).
- Not understood: 0xC511 = 3 for the monster's rings against 0 for their other half; it only decides the mask.
- Not reached: game over in real play, part 2 (Side B).
- Design asks: effects, see-through, outlines, colour differs, colour none
- Pace start: 20-24:4
- Pace keys: P
- Pace pass: 0xF529
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"

## Lessons
- [local: masks were looked for in the picture data] failed: the first sheet read each line as picture and mask and showed torn figures; the data has no mask, the game makes it while drawing; seen at once on the sheet, cost minutes
- [local: the whole recording and every picture asked before the design] worked: one log at both plotters gave all 105 pictures, their colours, places and callers, and showed that the first 15,000 frames the survey used hold only the first half of the figures

- [local: a second copier] failed: the design first knew three heads of the window copy; counting undo calls without a copy before them (1,153) showed the monster fight's own copier 0xC712; cost minutes, would have left its figures without sprites

## Friction
- reuse: [none: the screen copier matches army_moves' by code; read its notes at stage 1]
- retries: [none: no counted attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: a short simulator run to start play and measure the scroll step]
- scratch: [none: probes dropped]

## Technique use
- [none: no card or probe used at intake]

## Lesson use
- [none: no shared lesson opened at intake]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: save-under undone before the copy, figures as sprites, front waves cut the boat).
