# RoboCop 2 (128K, Ocean 1990 run-and-gun platformer)

Techniques: `patch.scratch-redirect`, `patch.display-atomic-switch`, `patch.pace-limiter`, `patch.preserve-r`

## Next session
Stage: B1 (hooks, engine, builds) done; the uncounted check passes all but the look, whose one complaint (corner dots the original has too) the shared look rule now knows. Inputs: robocop_2.z80 (the start state of the recording, with the code of the released game), robocop_2.rzx (one play of 83,175 frames, all seven stages to the end). The hooks: asm/robocop_2_hooks.asm; the verifier in nexclash/robocop_2.py.

## Snapshot and start (0b)
128K; snapshot taken from the recording: PC 0x9CB5, IM 2 (I=0xA4, vector 0xA4FF -> 0x5B5B -> 0x9CB4), DI, SP 0xBFFC, border 0, 7FFD 0x10, bank 0 at 0xC000. Plain .nex: tail at 0xA410 (filler, see Memory scan; the survey's 0x5FCF is WRONG: bytes the game reads in later stages and menus), printer buffer 0x5B00-0x5BFF is in use so keep_printer_buffer; simulated boot: the engine's own check.
Start keys (read from the recording's port reads, not run by hand): 2 at frame 276, 0 at frame 560; in play the keys 0, 6, 7, 8, 9 (Sinclair-style row).
- Recording proof: 129/133 chunks of RoboCop 2 (1990)(Ocean)(128K)[a].z80 in the recording's start RAM (97%; needs 64): proved, the recording holds the file to process
- File to process: RoboCop 2 (1990)(Ocean)(128K)[a].z80: the listed dump is not in the folder; this file holds 129/133 chunks of the recording start RAM
- Snapshot code: 0x5B5C is the 128K paging copy the game stores at 0x9DA0 and 0x9DB2; 0x9189-0x918A is the operand of LD HL at 0x9188, stored by 0x9159: both are runtime state, keep

## Suitability and coverage (stage 0)
Moving figures: likely (survey finding; preview shows figures on flat coloured paper). GATE: OK - every CALL site to the top plot routines in code that ran was reached. No open calls. 67 screen writers/callers never ran (first 15,000 of 83,176 frames analysed).
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: 0xA94D is the screen copier (SP POP/PUSH, 85% of pixel bytes); back buffer 0x8040-0x87FF. Buffer writers: 0xF786 and 0xF977 (SP-fed, LD (HL),E/D, 7.4M bytes, likely scenery), 0xAADA (SP-fed, reads IX+23, pages 7FFD: likely object drawer), 0x90E1 bank, 0x9308 (masked AND/OR into fixed 0x8236). Screen-direct plotters 0x9B31 and 0x940A draw only in the panel area (y 144-166). 0xA09E writes are read back by 0xA099 (32,768 bytes).
- observed: interrupts mostly off (5,748 accepted in 15,001 frames), HALT waits seen at 0xB54C (4,427) and others; game pace is its own run time. Times: see Pacing measurement.
- The crowded melt of frame 80,989 took 1.129 of the original's time until its sprites were looked up by lines of 8 (hook 3).
- demonstrated (JNext): 500 passes: 3.000 frames a pass, original and build, none late; shortest wait at the HALT 2,899 T original, 2,883 build. Before the drawer ran at 7 MHz 35 of 600 passes were a frame late (0.981). RISK: notes need a `Pace pass` address at B2.
- observed: 7FFD banks 0,1,4,6,7 paged at 0xC000, screen stays bank 5; R read by random at 0x7B90 and 0xB8D9; self-modified code 96 bytes (list in survey.md).
- settled at A1: figures are composed into the buffer with the scenery and take the window's one colour.
- settled at A1 (Patch plan): the drawer is 0xAA47 with 22 records; collisions read no pixels; the whole recording.

## Patch plan (STANDARD 4-5)
- First questions: clash: yes, hero, enemies, shots and scenery of a platform stage are all one colour with black; in the last stage he is white on white tiles. BASIC: no. Edition: 128K, one load. In play: yes. Relative: robocop and batman_the_movie, finished, same publisher, other engines.
- Seen: the whole recording, 83,175 frames, all seven stages to the ending; the design's table drawn by a program and compared at every picture.
- Structure: stage number 0xA8D3. 0, 3, 6 are platform stages: a pass is 0xB541-0xB59D: 0x9227 draws the scenery into the buffer, 0xBD23 the lifts (stage 4 only), 0xAA47 the figures, HALT at 0xB54C, panel, 0x9E79 a sign, 0x9308 the energy box, 0x9D80 music, the CALL at 0xB597 copies. 1 and 4 are the circuit (bank 3, 0xD6B9-0xD726), 2 and 5 the shooting gallery (bank 3, 0xF54B-0xF598).
- View: columns 2-28, lines 0-127. Buffer 0x8000-0x8FFF: line y at 0x8000 + 256 x (y AND 15) + 2 x (y AND 0x70), 32 bytes. One colour byte (0xA8DC) for the whole window: bright ink on black paper; only the energy box has its own cells.
- Records: 22 of 32 bytes from 0xA8A0 DOWN to 0xA600, later ones in front: +0 picture (0xFF none), +1 x/2, +2 bottom line, +5 picture step (added for 0x28-0x50, shifted), +6 facing 0/0x80, +0x16 not 0: no scroll and no fine shift, +0x17 blink (drawn when 0 or bit 0 set; it turns). When 0xA8E4 is even and not 0 the last two (the hero) are left out. Pictures from 0x18 up move with the scroll 0xA90F (pixels across) and 0xA910 (lines); the drawer itself writes the moved places back.
- Place: D = x + 32; column = D/4 - 8; the two low bits of D (turned when mirrored) choose one of four ready shifted pictures; top line = bottom - height + 1; nothing is drawn when the bottom is 0xC0 or more.
- Pictures: table bank 4, 0xC000, 4 bytes each: address, height, width with its natural side in bit 7; graphics in bank 1 for pictures under 0x38, else bank 4; rows from the bottom up, pairs mask, ink. 197 used entries (107, 123 and 199 are empty), 952 tiles of 16 x 16.
- Pixel rule: (scenery AND mask) OR ink. Ink is the light body, cleared pixels are the black lines and the black clothes.
- Who is who: 0-23 the hero (record 20 body, 21 legs; 16, 17 from the front; 21-23 falling); 24-35 with 40-55 the big robot (records 6, 7); 56-71 an enemy's legs (records 3, 5, 7), whose upper half is the record before: 92 gunman, 96 punk, 100 croucher, 108 machine gunner, 112 sniper; 104, 105, 106, 120, 121 the same five falling; 116 rocket man, 122 falling; 72-87 with 128-131 the small robot (124-127 a second head no run showed); 132 mine; 136, 140, 144, 192 missiles; 88 shots; 148-188 things to pick up (record 1); 196-198 explosions.
- Pixels of a sprite: ink is the body; what the mask clears is black and STAYS black (trousers, clothes, robots): inside, or outline where nothing lies above, below, left or right of it; a ring of 1 pixel is added only where the mask leaves the body bare; the joint of two halves is no edge; legs and body share one outline, it lies behind both halves.
- Routine 0xA94D: screen copier. Evidence: 0xA95B PUSH DE
- Routine 0xAA47: figure plotter. Evidence: 0x9004 LD (HL),A
- Routine 0x9493: attribute writer. Evidence: 0x9495 LD (HL),A
- Routine 0x97DD: rectangle filler. Evidence: 0x97E2 LDIR
- Chosen: patch.display-atomic-switch (hook.updates_visible_image true: 0xA94D copies to the shown screen); patch.pace-limiter (hook.faster_than_original true: the copier runs at 28 MHz, the rest of its time is waited out); patch.preserve-r (exec.game_reads_r true: 0x7413 LD A,R in play). Rejected: patch.scratch-redirect (same idea, but here the whole page changes, not an address; no slot card needed); patch.xor-shadow and patch.xor-overlay-keep-ula (mask and ink, no XOR); patch.clean-scenery (0x9227 already makes it anew each pass).
- Hook 1 (the CALLs of 0xAA47 at 0xB548, 0xB517, 0xB228; interrupts off): a spare copy of the page 0x8000-0x9FFF goes in, the game's own drawer runs on it (at 7 MHz), the game's page comes back: the buffer keeps clean scenery; records, time and R are the original's. Then the records shown become a list of sprites. The drawer's changed operands live in the spare page.
- Hook 2 (the CALL of 0xA92D at 0xB597; the game comes with interrupts ON, the copier's first DI is the hook's): colours and dots of sign and energy box into 8 sprites of their own, in front; the copy at 28 MHz behind the beam from line 84 on; the sprites change below line 128; the rest of the original's time is waited out: 52,130 T without memory waits (55,000 to 57,000 with them, by the line it starts at) and 52 a turn of the speaker. The registers are left as the copier's last line leaves them. In a model the copier must be CALLed with SP 0xC000 exactly.
- Hook 3 (0xA02D, the start of the melt's loop): the hook runs the 8,192 pieces itself, in the original's time, and takes the same 4 dots out of the figures' patterns, or puts them in (0xB51D). The loop's entry 0xA02F leaves no room for a hook with a way back at 0xA097.
- Hook 4 (0xB20C, 0xB239 and the CALLs at 0x9E4D, 0x9E50): each line of the figures' patterns goes with the line of the view, or comes with it.
- Which display lines: the original's copy begins at line 51 to 199 (middle 110) after the interrupt and needs 0.8 frames, first the right half, then the left. The build changes the whole view below line 128: over 210,634 figure rows none early, 1,764 one frame late, none more.
- replay proof: 20623 pictures, 83219 figures, 0 unexplained; changes 106, early 0, late 0 (figure rows one frame late at ordinary passes 1764 of 210634); scenes forced: 62 runs of real play from 31 places of all seven stages (127,894 pictures, 0 differ), lost lives, last life, game over, menu, second game, pause and go on, quit; not reached: pictures 14, 15, 20, 33, 34, 36 to 39, 124 to 127, 144 to 147, 160 to 163 (looked at on the sheet of the whole table); not understood: none
- Sprite memory: two halves of 64 patterns in turn, 56 for figures and 8 for sign and energy box; equal tiles share a pattern: 18 at once in the whole recording, at most 70 (the 8 of sign and box among them) sprites; 64 places for figures, 80 are kept. In a melt or door every sprite has a pattern of its own.
- Library: made by the build from the game's table: 282 tiles of 16 x 16 in palette entries, 36K in extra pages; the same for the whole game.
- Pace: decided by HALT at 0xB54C and the copier: 3 frames a pass (15,266 of 15,717), 2 in 82, 4 in 369. The wait at the HALT can be under 3,000 T (measured in the emulator; the design's 29,435 T were wrong), so hook 1 takes no time of its own: the game's drawer runs at 7 MHz, the list is made in the time won, the rest is waited out. Hook 2 takes the original's time.
- Interrupts: IM 2, 0x5B5B, handler 0x9CC8 (RETI alone) or 0x9CB4; interrupts are off but at the HALTs; music is called from the loop (0x9D80, bank 7). No hook stands over EI, HALT or DI.
- Paging: 0x7FFD is written in many places, always bank 5 on show; the hooks change slots 0, 1, 3 and 4 only and put them back; 0xAA47 pages banks 1 and 4 itself and ends with 0x10.
- R: 0x7413, 0x7B90, 0xB8D9, 0xBB3F read R in play, 0xF544, 0xF5AE, 0xF721, 0xF74E in the gallery, 0xD8ED in the circuit, 0x9A29, 0xA0D0, 0xB70B, 0xB770, 0xB955, 0x748A, 0x749F elsewhere: every hook gives back the original's R.
- Hook memory: hook page in slot 1, only while a hook runs with interrupts off; else the copy of the ROM is there. The game reads no ROM: with the ROM emptied from frame 560 (the first hooked place) on, the whole recording plays in step to its last frame with the same 88,340 figures; the addresses 0x1E00-0x3C96 of the first design were places inside bank 0.
- Sound: the copier turns the speaker itself (0xAA25 OUT (0xFE),A): 32 passes a call, about 1,600 T each; a turn at every 0xAA1C-th pass, and 0xAA1C counts as 0 behind the first half; 7,406 turns in the recording. Hook 2 makes each turn at its old place, at most 852 T beside it.
- Memory scan: 0xA410-0xA4EF: 0x5B filler below the interrupt's vector, never read, written or run in the whole recording and 31 runs of forced play: the place for a start-up tail. 0x5FCF is texts, not free. 0x6AE8 is the key definition's code, not free. No blank stretch of 64 bytes in banks 2 and 5.
- Reads its own picture: no: see Dependency investigation.
- Replaced loop: 0xA02D-0xA0A5: the hook runs all 8,192 pieces itself and leaves by the routine's own RET at 0xA0A6, never back into the loop
- Figure buffer: 0x8000-0x8FFF: drawn by 0x9004-0x9044, 0x911F-0x9150, 0x951C-0x9540, 0x9726-0x9740, 0x9D16-0x9D30, 0x9E79-0x9EE0, 0x9F1E-0x9F50, 0x9308-0x9397; copied by 0xA92D-0xAA46, 0x9E4D-0x9E78, 0xA02D-0xA0A6: the figures are sprites, not drawn into it
- Nearest finished game: batman_the_movie (figures from the game's records, one switch at the copy). Different here: the drawer runs unchanged on a spare page.
- Default 1: met: hero, enemies, shots, missiles, things to pick up and explosions of the platform stages are sprites, solid.
- Default 2: met: scenery, lifts, panel, energy box, sign and portrait stay on the ULA. Circuit: the cursor moves by whole tiles and brings its own cells, no clash. Gallery: targets stand still in black windows, the sight is two lines over the whole view. Both stay as they are.
- Default 3: met: the records' order, higher in front.
- Default 4: met: one fixed colour a kind: hero bright white; gunman bright red; punk bright magenta; croucher, sniper and rocket man bright red; machine gunner bright magenta; small robot bright red; big robot bright magenta; mine bright magenta; missiles and explosions bright red; things to pick up bright white; shots white inside their black edge (the original's are black but for one dot, lost on dark ground). Provisional. One table, no hook knows a colour.
- Default 5: met: kept as the original: frame 9655 hero, punk and shots stand in the view in both pictures; no label turns sprites off, figures go when the game clears the view (doors, melts: with it).
- Player colour: chosen ink 7, bright 1: the brief of this build (not the owner), 2026-12-27, "Hero bright white (measured clear in every stage; the original gives him no colour of his own": the window has one ink for scenery and figures, it changes with the stage; dark white, the default, is hard to see in 42 % of the pictures looked at, bright white in none
- Player figure: frame 2399, 123,72-149,111: records 20 and 21, the box is their pictures
- Figure outline: mask: 1 pixel, black, above, below, left and right; the black the game's own mask gives stays; one outline round the two halves of a man. Every figure's tiles hold a margin of 1 pixel, outlined or not. NXC option `No figure outlines`, off
- Holes: mask 1: open: what the game does not clear stays scenery (between the legs)
- See-through effect: no: mask and ink; the default (solid) stands
- Attribute squares: none left: figures never wrote colours
- Figure colours: fixed: none is ever set by the game
- Paint names: robocop, gunman, punk, croucher, machine_gunner, sniper, rocket_man, small_robot, big_robot, bullet, mine, missile, item, explosion: body 1, inside 2, outline 3 of a palette row each, 4-15 free; legs take the row of their body. Scenery map 0xE800, bank 0.
- Items: sprites, bright white, each inside its own shape
- Controls: menu 1 keyboard, 2 Sinclair, 3 cursor, 4 Kempston (the game's own, kept), 5 define keys, 6 scores; read from the code and tried in the simulator, no person confirmed them. The pause key is defined with the others.
- Hide 0xA0A6: the original keeps its figures +0 frames (recording): the end of a melt; until then the figures melt piece by piece with the picture.
- Beam 0xB597: line 110 in the middle; screen and sprites change between line 128 and the next picture's first line.
- Texts over the window: the sign of stage 1 (0x9E79, lines 7-14, x 24-103) and the energy box (0x9308, lines 5-18, x 176-222) stand in front of the figures by their own masks: eight sprites hold their dots in the cells' own colours. The sign's ends take a step at each drawing and its flags may be gone before the copy.
- Cells that hide a figure: none: the view's cells all have a light ink.
- Rooms: all seven stages by the recording; every enemy kind met; forced play from 31 places met no new picture.
- Clean scenery: possible: 0x9227 draws the whole view anew each pass, before the figures
- Smooth redesign: flagged. It scrolls by 2 pixels across and 2, 4, 6 or 8 lines up or down, about 16 times a second, with the hero in the middle; 0x9227 draws the whole view each pass from a map at 0xE800 (bank 0; steps 0x258 and 0x30; ready shifted tiles 16 pixels wide). Writers of the view: 0x9227, 0xBD23 (lifts), 0xAA47, 0x9E79, 0x9308. Step 1 (figures glide) and step 2 (view from a layer that slides) both look possible; nothing is built for it.
- Blitter evaluation: CPU: 3,456 bytes of view and at most 6,912 bytes of patterns in half the time the original's copy takes; a DMA would save nothing that is needed
- Draws 0xF78C-0xF7D9, 0xF7F4-0xF84C, 0xF866-0xF8BE, 0xF8D8-0xF930, 0xF94A-0xF9A2, 0xF9BC-0xFA14, 0xFA2E-0xFA86, 0xFAA0-0xFAF8: scenery tiles into the buffer, stays.
- Draws 0x9004-0x9028, 0x911F-0x9137, 0x951C-0x9528, 0x9726-0x9736, 0x9D16-0x9D28, 0x9F1E-0x9F36: the drawer of the records, sprite.
- Draws 0xBEC0-0xBED2, 0xBEFB-0xBF01: lifts and their pieces, behind the figures, stays.
- Draws 0x9319-0x9337, 0x9380-0x9386, 0x938E-0x9397: energy box and its colours, stays, in front.
- Draws 0x9EA2, 0x9ED1-0x9ED7: the sign, stays, in front.
- Draws 0xA95B-0xA9F5, 0xAA0B-0xAA14: the copy, stays, scenery alone.
- Draws 0xA025, 0xA09E: the melt, erases; the figures melt with it.
- Draws 0x9E6B: the wipe by lines, erases; the figures go and come with it.
- Draws 0x97E1-0x97E2: fills, stays.
- Draws 0x9171, 0x9198, 0x9485-0x9495, 0x9A2F, 0x9B47-0x9B56, 0x9B70, 0x9C77-0x9C7E, 0x9D44: texts, clock, panel and their colours, stays.
- Draws 0x941D-0x943D, 0xA138-0xA141, 0xA22A, 0xA246-0xA24F: score, portraits, lamp colours, stays.
- Draws 0x67F2, 0x680E, 0x6721, 0x682C-0x6835, 0x68E0, 0x7001, 0x7022: picture and text pages between stages, stays.
- Draws 0xA1D9: the frames left and right of the view, stays.
- Draws 0x7C09-0x7C18: changes tiles of the scenery (moving belts), stays.
- Draws 0xD710-0xD721, 0xD75F, 0xD8AA-0xD8D7, 0xD8EF, 0xD904, 0xD945, 0xDAD3-0xDB07, 0xDB51-0xDB5A, 0xDC65-0xDC6B, 0xDD24-0xDD71, 0xDDAE-0xDEE7: the circuit, stays.
- Draws 0xF46E, 0xF44F, 0xF523, 0xF624, 0xF6BF-0xF6C2, 0xF6D7, 0xF6F0-0xF6F3, 0xF708, 0xFA02-0xFA0B, 0xFA2A, 0xFAA0-0xFAED, 0xFB28-0xFCDD: the shooting gallery, stays.
- Rewritten in the drawing code: 0x9031, 0x903B, 0x9139, 0x9142, 0x914E, 0x9408, 0x9531, 0x953B, 0x9608, 0x9611, 0x961D, 0x9738, 0x9C0F, 0x9C19, 0x9D2A, 0x9E08, 0x9F38, 0x9F41, 0x9F4D (the drawer's operands, in the spare page), 0xF7E1, 0x934A, 0x9EDC (kept stack): none in a hooked instruction.
- Event first start: 0xB51D: the first picture melts in with its figures.
- Event menu: no figures; texts by 0x9540.
- Event room change: 0xB1DE (doors): the view goes line by line, 2 lines a frame, lines 0, 1 of every four, then 2, 3, in 64 frames, and comes the same way; the figures' lines with it.
- Event lost life: 0x976A: figures stay, the hero falls and comes again in the same view.
- Event game over: 0x675E: figures melt with the view from 0xA015, 80 frames; then the picture page.
- Event second game: as the first start.
- Event pause: 0x9C1E: the picture stands, figures stay, no text.
- Event box: none in the view but the energy box.
- Event pick-up: record 1 goes off, the scenery alone in the next copy.
- Event level end: 0x678A, 0x6E3C or 0x675E, then 0xA008 or 0xA011: figures melt with the view.
- Event ending: 0x70A3: a text page, no figures.
- Not understood: none. Not reached: pictures 14, 15, 20, 33, 34, 36-39, 124-127, 144-147, 160-163: made by the build like the others, looked at on a sheet of the whole table.
- New feature: figures in fixed colours, solid, with a black outline
- Design asks: effects, outlines, colour differs, items
- Look moment 1: hero white with his black lines, clear of the plant behind him; croucher's shirt and hands bright red, trousers black as before; three white shots, the third one lost in the plant in the original; energy box, scenery and panel the same.
- Look moment 2: croucher at the left edge cut there as in the original, his gun arm clear over the reels; hero whole in front of the pipe; box and scores the same.
- Look moment 3: hero between the pipes, legs apart from the scenery behind; the shot at the right edge cut there; nothing left of the men of moment 2.
- Look moment 4: standing man and falling man bright magenta, hero in front of the falling one as before; clock white where it stood; lifts and box the same.
- Pace start: 270-280:2; 555-565:0; 1100-1110:0
- Pace keys: 7
- Pace pass: 0xB548
- Pace loop: 0x9E24: 0.9857 worked out over the recording: 1152 waits, all with hook work, 17 end a frame late: the first line of 17 of the 18 doors, whose hook takes 86,287 T once
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look: agent-judged 2026-12-27, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: the outline of 3 of 18 figure(s), never read at any moment (first frame 3811 at (131, 109): a line with corners that the original has too: drawn by the game, or its mask's surround (then up, down, left, right only)); the outline of 3 black figure(s) beside outlined ones (first frame 2011 (build frame 2007) at (31, 94)): a black outline would look the same: look; d not judged: which figure is in front: no overlap at any moment tells it (two first meet at frame 1177, (118, 78): look there); f not judged: 1 figure(s) only crossed cells whose ink is their colour (first at frame 1615 (24, 4)): one read from the cell would look the same; g not judged: items the notes keep on the ULA ("scenery, lifts, panel, energy box, sign and portrait stay on the ULA"), where they have the game's attribute squares: convert them, or `- Attribute squares: kept: <reason and evidence>`; h not judged: the gaps of 11 of 12 figure(s), never told from the scenery in the sprite's place and pose (first frame 2011 (build frame 2007) at (26, 108)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-27, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Results
- demonstrated (simulator), ROM emptied from frame 560: the whole recording, 83,175 frames, all seven stages: 15,738 copies, 15,780 drawings, 88 melts (24 of them on platform stages, 20 with figures) and 18 doors (2,304 lines) compared: registers, memory, screen, sprite layer, speaker (7,406 turns): IDENTICAL; 88,340 figures, 46,260,472 sprite dots, at most 70 sprites.
- demonstrated (simulator): 203 unit cases each with and without outlines pass; 20 broken builds caught.
- Seen side by side (build before the last repair of time): stages 1, 4 and 7, the energy box over a figure, a door going and coming, a melt halfway.
- Limit, made-up case only: a first copy after a door or melt that starts at view line 130 or later with the sign on can end a frame late; none in the recording.
- Circuit and gallery stages have no hook at work: they run as in the original. Seen in JNext from start states taken in the recording (frames 16900, 22956, 45642, 81687): last platform picture, reports, circuit, gallery, ending and name table are the original's, no figure left over; the gallery's targets come up at random.

## Engine (as built)
- Pages: 26 hooks, lists and tables; 27 the figures' lists and the patterns of sign and box; 28 the drawer's spare page; 30-33 the patterns of a melt or door as they are now and whole; 34-38 the tiles. Stubs in the filler at 0xA468.
- Time account: hook 2 looks at the raster line at its start and leaves when the original's lines for that start have passed; the melt counts 2 and 254/256 lines a piece (221/256 when only the view melts, 191/256 for the 22 columns of circuit and gallery), both measured with memory waits.
- Paint: body, inside and outline are palette entries of the tiles; `dress_figures` changes them in a finished build, and makes the no-outline build byte for byte.
- A copy that starts late (line 245 to 300) puts the sprites up first and runs before the beam.

## Pacing measurement
- demonstrated (simulator, memory waits counted): 15,738 copies 1.0027 of the original's time together, one copy 0.9961 to 1.0079; a melt 1.0003 to 1.0011 (one with a fuller start 1.0075); the drawer with its hook at most 2,186 T longer (where it draws next to nothing), never shorter; a door's hook 86,287 T once, 3,622 T a line, and the door waits at a HALT a line pair.
- The crowded melt of frame 80,989 took 1.129 of the original's time until its sprites were looked up by lines of 8 (hook 3).
- demonstrated (JNext): 500 passes: 3.000 frames a pass, original and build, none late; shortest wait at the HALT 2,899 T original, 2,883 build. Before the drawer ran at 7 MHz 35 of 600 passes were a frame late (0.981).

## Dependency investigation
The whole recording was replayed with the figures taken out of the buffer: all memory equal at 20,630 places but dead bytes under the stack. The registers the copier leaves hold picture bytes: 126 passes run on with other values there, nothing reads them.

## Lessons
- [local: the drawer stands in its buffer's page] worked: a drawer whose own code stands in the same 8K page as its buffer can run unchanged on a spare copy of that page; a replay of the whole recording shows whether anything outside reads what it wrote.
- [local: the first sheet of the whole recording showed it] failed: ink taken for the black lines: the hero came out as a negative although every pixel of the replay agreed; the replay in the original's colours cannot see it, only the look at the build's colours can.
- [local: the hook's stack holds the game's registers, HL no longer does] failed: a hook read HL after its entry macro had used it; every door line went to one line. Made-up door cases showed it at once. Warning: a rare event needs its own unit case before the long replay.
- [local: a sign on a byte tested with BIT] failed: BIT 7 changes the sign flag, a jump on the sum before it then goes wrong; sprites at the lower edge were left out of the melt. Warning: test the flag before another flag instruction.
- [local: the last turn of the speaker] failed: a pitch that ends exactly in the last pass lay behind the wait and was lost, 3 times in 5,029 copies; found by counting the turns of every pass, not the total.
- [deferred Open: reconsider when the verifier rules are next edited] failed: the melts of circuit and gallery stages have no figures, and the check went home before it looked at their time: they ran 9 % too long. Another check never ran: its count was 0. Warning: count what every check looked at, and time every use of a hook, with figures or without.
- [local: a wait the design took from the simulator] failed: hook by hook all times were right, yet passes ran a frame late: the free time at the HALT was a tenth of the figure in the design. Warning: log the wait at the frame's HALT in the emulator, original and build, before a hook spends it.
- [local: the game's mask holds the black edge of every figure] failed: the mask's black edge was called inside, so the option `No figure outlines` changed next to nothing; the paint check found it, no replay could.
- [deferred Open: reconsider when a shared unit runner keeps states] worked: a state kept from one build holds that build's code: put the code of the build under test in when it is loaded, or a planted fault is never run.
- [local: 0x5FCF and 0x6AE8 hold texts and key-definition code] failed: the tail the survey offered (0x5FCF) and a stretch no run touched (0x6AE8) are texts and the key definition's code: read a stretch before calling it free.

## Open
- Shared unit runner that keeps states; verifier rules: see Lessons.

## Friction
- reuse: [none: survey only]
- retries: [repair: name the loops with a HALT of their own before the last stage] the pace of the doors' loop was asked for only in B2; the look's outline fault, start keys that never reached play and a hook over an entry point were ours
- environment: [none: no workaround]
- hand-rolled: [local: replay of the whole recording with side by side pictures; the time of the copier and the melt with memory waits]
- scratch: [none: scratch kept outside the repository]

## Technique use
- patch.scratch-redirect: used
- patch.display-atomic-switch: used
- patch.pace-limiter: used
- patch.preserve-r: used

## Lesson use
- [none: no shared lesson read]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-24 stage A1 (design, replay proof over the whole recording).
- 2026-12-27 stage B1 (engine, unit cases, broken builds; no counted check yet).
