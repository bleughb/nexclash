# Pang (128K, single-screen balloon shooter: a player with a harpoon, bouncing balls)

Techniques: `patch.scratch-redirect`, `patch.display-atomic-switch`, `patch.preserve-r`, `patch.restore-speed`

## Next session
Stage: 1.3, with the painted scenery and the Atari ST music, played by the owner on a real Next (KS3) on 2026-12-30: good. Next: B3.

## Snapshot and start (0b)
128K; PC 25212 (0x627C); IM 2, DI, I = 0x80; up to 1022 bytes below the interrupted SP; border 0. Plain: pang.nex: tail at 0x5C20 (128 bytes no instruction read or wrote over the recording); 0x5B00-0x5BFF kept (38 bytes the game reads there, first 0x5B66); simulated boot: the engine's own boot_check.
- Recording proof: 196/377 chunks of Pang (1990)(Ocean)(128K)[a].tap in the recording's start RAM (52%; needs 162): proved, the recording holds the file to process
- File to process: Pang (1990)(Ocean)(128K)[a].tap: the listed .tzx has a coded loader, only 40/388 of its raw blocks are in the recording (loaded on a 128 in the toolkit it holds 55/81, the same game), while this tape of the same release proves 196/377; no trainer tag
- Snapshot code: 12 differing code bytes are run-time writes (0x1018A ...; the check found the game writes or moves them itself), not a patch; keep

## Suitability and coverage (stage 0)
Moving figures: yes (the player, the balls, monsters over a painted backdrop). GATE: CHECK - 1 CALL site unreached (rectangle filler). Clash: none (one attribute per level): the gain is figure colour and a solid figure over the backdrop.
- Open call 24121 -> 29367 (0x5E39 -> 0x72B7): none in 976705 frames explored from 5 starts; nearest code run 25 bytes away at 24146 (0x5E52). Disposition: entry: the hook stands on the entry of the rectangle filler itself (0x72B7 `LD HL,0x4000` becomes `CALL e_off`), so this caller, the page after the last stage, is covered like the other two (0x5D9E, 0x5DAD)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: keys: Kempston left, right, up, down, fire (recording); the snapshot waits at STOP TAPE AND PRESS FIRE and Kempston fire starts level 5-13 (tested in the simulator, fire held at frames 45-60).

## Patch plan (STANDARD 4-5)
- First questions: clash: by two colours, not by cells: a stage's whole picture has one ink and one paper, and the figures are drawn in them. Telling the figures from the picture is the gain. BASIC: no. Edition: 128K, the [a] tape. In play: yes. Relative: none known.
- Seen: the whole recording, 36,352 frames: stages 13 to 24 of 51, five places, one player; two players and random keys from nine of its states: 1,234 passes. Hit, game over and time over forced.
- Structure (read at A1): in play the whole game is one interrupt handler, 0x5E95 to 0x5ECC, behind JP 0x5E6A. A pass: 0x6826 shows the finished screen (page 5 or 7) right after the interrupt, 0x73D1 draws the stage's picture into the other one (compiled code at 0x8CCE, 144 lines of 30 bytes), then the figures: items 0x6512, balls 0x83F8, ropes 0x6B2A, shots 0x665A, players 0x6843.
- Pace of the original: every pass of the recording takes 2 frames; it is 1.24 to 1.77 frames long with memory waits.
- Routine 0x8463: figure plotter. Evidence: 0x8543 LD (BC),A
- Routine 0x8B52: figure plotter. Evidence: 0x8B5E LD (BC),A
- Routine 0x73D1: screen copier. Evidence: 0x8CCF LD (HL),$00
- Routine 0x6A0D: attribute writer. Evidence: 0x6A10 LD (HL),C
- Who is who: balls: 24 records of 8 bytes at 0x8338 (bit 7 in use, low 2 bits size), 12 at once at most; players 0x5DE8, 0x5DFE; items: four of 4 bytes at 0x6502; shots: eight of 6 bytes at 0x662A; ropes: four of 10 bytes at 0x6B02; the aeroplane (0x6FE0), (0x6FE1).
- Pictures: a byte of mask (AND) and a byte of ink (OR) in turn: balls 0x7EF3, 0x7C23, 0x7663, 0xED40, each eight times for the eight places in a cell; players 32 of 144 bytes from 0xDB40 (the last 16 are the first 16 moved by 4 pixels); items 0xFC00 to 0xFD80 (list 0xFBE0); tags 0x68EB, 0x691B, 0x694B, 0x697B; plane 0xFBFC in page 1, moved by two pixels three times. Moved and mirrored ones share their patterns.
- The rope is no figure plotter: 0x6B7F writes its pixels into the operands of the compiled picture (0x6CEF to 0x6D2E) and keeps the old ones; 0x6D38 puts them back. It is seen one pass later than the other figures.
- Chosen: patch.scratch-redirect (render.target.back_buffer true: 0x683F LD ($73D6),HL; plot.call_target_redirectable true: 0x8507, 0x6618, 0x66FA, 0x68DF LD HL,($73D6) are the only four places where a figure gets its line table; screen.gameplay_reads_figure_pixels false: the trial below; mem.hook_page_slot_free settled: only the line table of constants is needed, in the ROM copy); patch.display-atomic-switch (hook.updates_visible_image true: 0x683D OUT (C),A shows the finished picture and the sprites change in the same border). Rejected: patch.pace-limiter (0x5ECB EI, 0x5E6A JP $5E6A: the game waits itself); patch.xor-shadow, patch.xor-overlay-keep-ula (no XOR: 0x853B AND E); patch.attribute-shadow (no figure writes a colour); optimise.pattern-cache (under 80 patterns); patch.pixel-ownership (the ink would stay the scenery's).
- Design, patch 1 (no hook): the operand of the four LD HL,(0x73D6) becomes the address of a word that points to a table of 256 equal addresses in the ROM copy: every figure is drawn in full, in its own time, into the ROM, where nothing is written. No register, flag or R differs.
- Design, patch 2 (no hook): 0x6CEF, 0x6CF8, 0x6D01, 0x6D0A, 0x6D13, 0x6D1C, 0x6D25, 0x6D2E LD (HL),A become CP (HL) (both 7 T, the flags are not used): the rope stays out of the picture; what is put back later is what is there. Patch 3: 0xC742, 0xC74A, 0xC752 in page 1 the same way: the plane.
- Design, hook 1 (0x683F, 22 D6 73, just after the OUT that shows the finished screen): do the store, then show the sprites noted in the pass that drew this screen, then note the four ropes (0x6B02, 0x6B0C, 0x6B16, 0x6B20) and use that note at the next show. Shots are read here from 0x662A (nothing changes them between their drawing and here). SP is the game's own stack. All callers: 0x5E99, 0x6340, 0x7248.
- Design, hook 2 (the four words at 0x8449, 0x8451, 0x8459, 0x8461, where 0x8523 JP (HL) goes): note size, line (0x850B) and pixel column (0x8513) of a ball, go on to 0x8528, 0x85A2, 0x8627 or 0x86D0. Here SP points into the picture: no CALL, no PUSH; free are A, BC, DE, HL and IY; IX, HL' stay. A ball that blinks (0x84D5) does not come here, so it has no sprite in that pass: right by itself.
- Design, hook 3 (0x68E8 and 0x6627, both JP 0x8B52, become JP to one stub): note picture (SP), column (0x8B55) and line (E'); picture below 0x8000: a tag, 0xFC00 up: an item, else a player. B, HL', SP stay. A player that blinks after a hit is not drawn (0x6890) and has no sprite then.
- Which display lines: 0x683D runs 260 T after the interrupt, 63 lines above the picture, in every pass; sprites set there at 28 MHz are ready before the first line. The one other place is 0x6340 (start of a stage), wherever the beam stands, once, as the original's own change of screen.
- Pace: figures drawn into the ROM have no memory waits: a pass is up to 2,100 T shorter; the hooks take 2,000 to 3,300 T at the flip and 333 T a player, tag or item, and win 354 T back a ball. A pass still ends in its second frame: 1.00.
- Sprite memory: 4-bit patterns: 65 of 128 as built; 63 are left for own copies (below). Most sprites: under 90 of 128.
- Hook memory: stubs and the table of equal addresses in the ROM copy (constants only; its characters at 0x3D00 are used by the game's texts, 0x7185 ADD A,0x3C), the hook page at slot 0 while a hook runs. Nothing in the game's RAM. No variables in 0x2000-0x3FFF of the ROM copy.
- Reads its own picture: no: the recording run twice, with and without figures: all 128 KB equal at the end but the patched bytes.
- Memory the build uses: in the game's own RAM only the start-up tail 0x5C20-0x5C9F: over the whole recording never run, read or written. Hooks, line table: ROM copy 0x2800-0x3AFF (the game runs no ROM code and reads only the character set, 0x3D00-0x3ECF); variables, notes, stack: Next page 21; patterns: Next pages 40 and 41.
- LD A,R: 0x5EC6 (kept at 0x5E14, used at 0xC098 for a bonus), 0x89FD (which item falls), 0xC957: R must be as in the original at the end of every hook.
- Default 1: met: balls, players, tags, items, shots, ropes and the plane are sprites, solid; 0x8463 has one caller (0x8434), 0x8B52 is reached from 0x68E8 and 0x6627 only.
- Default 2: met: picture, blocks, ladders, frame, panel, texts, map stay on the ULA.
- Default 3: met: ropes, items, balls, shots, players, tags, from back to front, in the order of the records. Blocks and ladders are never in front of a figure.
- Default 4: met: one fixed colour a kind from a table: player 1 dark white, player 2 bright cyan (the tags the same as their players), balls bright white with a black body (the game's own white; bright yellow and bright magenta are never on its screen, so they are options), ropes and shots bright white, items bright green, plane bright white. No screen cell is read. Provisional.
- Default 5: met: figures stay as long as the original shows them, see Hide and Event.
- Hide 0x7293: the original keeps its figures +0 frames (recording): this is the jump after the wipe's eighth step (0x7296 follows it): the picture has been wiped by then. The wipe before it (0x7257-0x7295) takes eight steps, about 32 frames, 4 a step: step n clears the pixel columns 0 to n-1 of every cell, figures with it.
- Hide 0x72B7: the original keeps its figures +1 frames (forced game over): the whole screen is cleared from the top.
- Hook 4 (0x724B, CD 9A 72, does 0x729A too): the wipe begins: every figure on show gets patterns of its own (63 of the 128 are free; equal ones are sent once; all are loaded again by hook 10). Hook 5 (0x7293, C2 59 72, by JP: SP stands in the line table 0x67FA here; not 0x7296, whose operand 0x7253 writes): after step n it clears in them the columns that lie on screen columns 0 to n-1 of a cell; after the last step it takes the sprites off. Hook 7 (0x72B7, 21 00 40): sprites off.
- Beam 0x683F: sprites change 63 lines above the picture and are ready 15 to 18 lines after the interrupt; at 0x7293 and 0x72B7 wherever the beam stands, as the original's own wipe.
- Texts over the window: "GET READY" (0x636D, row 8 from column 12, blinks with blanks), "TIME OVER" and "GAME OVER" (0x63D4, 0x63DD and after 0x63F7, row 8): the letters' cells cover the figures in the original. Hook 8 (the five CALLs 0x636D, 0x63D4, 0x63DD, 0x6406, 0x640F; 0x7179 runs for every text): a text on the screen on show cuts its cells out of the figures there (own patterns); play that goes on shows them whole again; the flip just before the wipe (0x7248) keeps the cut, for the text stands on both screens.
- Cells that hide a figure: none: ink and paper differ in every cell of the window in the recording.
- Hook 10 (0x5E52, CD 6D 5E): a new stage: load all patterns, forget all notes. The first stage's set-up lies before the start file: the start-up loads the patterns too.
- Hook 9 (corrected at B1: 0xC727 in page 1, FD 22 B6 C6, by JP; the operand of 0xC758 is written at 0xC6EF): the plane at (0x6FE0) and 0xFE, (0x6FE1), 8 pixels right and down. It flies over the frame's right side: the sprites' window is the whole screen for it, and the game's window again from the next stage's start.
- Hook 11 (new at B1: 0x8434, CD 63 84): the ball plotter's own sums run at 28 MHz, its drawing at the game's speed: 354 T a ball back, which pays for the hooks: with two players and ten balls the original's pass takes 142,172 T with memory waits, two frames are 141,816.
- Figure colours: game: none: no figure has a colour of its own; a block that breaks is scenery (0x6C26)
- Attribute squares: none left
- See-through effect: no: mask and ink (0x853B AND E, 0x853C OR D): the balls are solid discs in the scenery's paper with a rim in its ink; the default (solid) stands
- Player colour: dark white
- Player colour, look at it: with its black ring dark white is seen on all three kinds of stage; bright yellow is stronger (run/design/choice.png).
- Ball colour, look at it: bright white lines on a black body with a black ring; NXC options `Balls yellow` (bright yellow lines, black body) and `Balls magenta` (magenta body, white rim and shine): run/design/final_choice.png.
- Player figure: frame 3701, 104,129-118,151: record 0x5DE8, moved by the Kempston stick of the recording; the box is the ink of its picture 0xEB00 at the place the plotter gets
- Figure outline: mask: the pictures bring their own ring of paper; of it stays 1 pixel above, below, left and right of the ink, black. NXC option `No figure outlines`, off: pattern data alone (figpaint)
- Holes: the game's own mask: gaps between the legs stay open
- Figure mask: ball_2 frame 0 0,0-14,12 body: a ball partly behind two others: they cut its rim open at the top, so its inside reaches the outside; the game's own mask (first byte of each pair at 0x7C23) clears every pixel of it
- Items: gun, double rope, clock, bombs and food are sprites
- Paint names: RECOLOUR (KINDS), COLOURS, colour_identity, scenery_map (compiled lines at 0x8CCE, block map 0x5F00); lines, inside, outline = entries 1 to 3, 4 to 15 (12) free for paint; 53 pictures, margin round all but the rope's pieces
- Controls: a player joins with his own fire: 0 or 5 (the two Sinclair sticks), SPACE (keys), Kempston fire (0x6304 to 0x6328); the game's own Kempston is kept. H pauses.
- Rooms: stages 13 to 24 of 51 in the recording (byte 0x6FDB); the others with 1.1 (five recordings, stages 1 to 51).
- Clean scenery: possible: drawn whole in every pass: the ULA holds the scenery alone
- Smooth redesign: none: one still picture a stage
- Blitter evaluation: CPU: a flip writes 5 bytes a sprite (at most 40 sprites: 200 bytes) in 2,000 to 4,000 T; patterns go to the sprite memory only at a stage's start (16 KB, 44,456 T, no figure on show) and while a text or the wipe cuts figures (at most 5,128 T a step of about 280,000 T): nothing for the blitter
- Draws 0x853D-0x8543: balls of size 0: sprite.
- Draws 0x85B8-0x85C4: balls of size 1: sprite.
- Draws 0x863D-0x864F: balls of size 2: sprite.
- Draws 0x86E6-0x8704: balls of size 3: sprite.
- Draws 0x8B5E-0x8B6A: players, tags, items: sprite.
- Draws 0x670A-0x6722: shots: sprite.
- Draws 0xC742-0xC752: plane: sprite.
- Draws 0xC6C7-0xC6CF: map behind the plane put back, erases; writes what is there already.
- Draws 0xC675: map copied to the screen, stays.
- Draws 0x8CCF-0xBFFB: the stage's picture with its blocks and ladders, stays.
- Draws 0x6A10: colours of the blocks, stays.
- Draws 0x6C26, 0x6C69: colours of a block that breaks, stays.
- Draws 0x67AE-0x67F4, 0x6EB7-0x6EC8, 0x716C: frame, digits, lives, stay.
- Draws 0x7189-0x71A5: texts, stays; in row 8 they cut the figures.
- Draws 0x7279: wipe of the window, stays; the sprites follow.
- Draws 0x72AB-0x72C7: colours of the window, whole screen cleared, stays.
- Draws 0xC0AD-0xC0AF, 0xC8EB-0xC91C: panel's name of the place, portrait of the bonus page, stays; no figures then.
- Draws 0xC96E-0xC98B, 0xCBE9, 0xCC0C-0xCC1C, 0xCD9B: title page with the talking girl, stays; no figures then.
- Rewritten in the drawing code: 0x850B, 0x8513, 0x8525, 0x8534, 0x8598, 0x8B55, 0x8B6F, 0x73D6, 0x6725, 0x6CA8, 0x6CBD, 0x7278, 0x7291, 0x7297, 0xC759; 0x8CCE on: the compiled picture.
- Event first start: "GET READY" over the first picture with all its figures; figures stay, cut by the text.
- Event menu: figures none.
- Event room change: as level end.
- Event lost life: the hit player flies off (pictures 0xE320, 0xE3B0) in normal passes, then the wipe; figures go at 0x7296 (forced).
- Event game over: text over the picture for 100 waits, figures stay, cut by the text; then 0x72B7 (forced).
- Event second game: as the first start.
- Event pause: 0x6FE2 waits in 0x7037 with the music on, figures stay (forced).
- Event box: none.
- Event pick-up: the record at 0x6502 loses bit 7; the sprite is gone with the next pass.
- Event level end: the last ball is gone, the wipe takes player and rope, figures go at 0x7296; bonus page or map.
- Event ending: after stage 51 (0x5DE2 CALL 0x5E39): the whole screen cleared at 0x72B7, a page of its own; no figures. Seen with 1.1.
- Not understood: none. Not in a recording: a second player (forced).
- Design asks: effects, outlines, colour differs, colour none, items
- Pace start: 45-60:K:FIRE
- Pace keys: K:LEFT, K:RIGHT, K:UP, K:DOWN, K:FIRE
- Pace pass: 0x6826
- Approved by standing answers of 2026-12-19 (sha256 071cc36e4a1d0fe78cdf9539c38149499cf3d4312303f6069f63b657b738a5c3): 2026-12-19, "your list is good"
- Look moment 1: build 0ac348b7: same place and clock (1:38); seven balls top left, the later in front as in the original; dark white player on white ground.
- Look moment 2: build 0ac348b7: same place (1:28); seven balls top right, whole, in front of the green beam; the front ones cut the ones behind.
- Look moment 3: build 0ac348b7: same place (1:18); three small balls on the hatched rock; the pair at the right edge whole.
- Look moment 4: build 0ac348b7: same place (1:08); the hit player across the green beam in one dark white; no square round any figure.
- Speed revisit: 2026-12-23, pace 0.9986 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-23, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: frame 661: a gap of ball_2 at (231, 39) is open, the notes call it body; d not judged: no overlap at any moment (two first meet at frame 75, (66, 14)); f not judged: 3 figures only crossed cells of their colour; h not judged: the gaps of 6 of 19 figures; 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-23, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator)); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Stages without the tape
Behind the main program the tape has five blocks of stages (0x3000 bytes, twelve stages each; the last 0x1400), which the game asks for on its journey. The patch brings them along from the player's own tape:
- `stage_banks(tape)` puts them into banks 16 to 19, one per half bank, from a .tap or a .tzx (the .tzx gives each block its own flag byte, the .tap copies 0xFF).
- `fed_start(start)` puts a short routine in place of the call to the tape routine: slots 0 and 1 show the block, LDIR takes it to 0xC600, the ROM comes back; no prompts. Three places (docs/sites/pang.json, `local.tape.*`).
- `delivery_tests(start, tape)`: the blocks equal the ones the original loads, registers and stack as after a load; two broken routines are caught.
- The start itself: `python -m nexclash.tapestart "Pang (1990)(Ocean)(128K).tzx" --machine 128 --at 0x5D6B --clear 5B00-5B57 -o START.z80`. 0x5B00 to 0x5B57 has to be zero, or the start-up tail goes onto the game's own code at 0x5E96.
- `auto --tape TAPE` builds with the stages in; without it the build is what it was.

## Build (B1)
- Engine `pang`: hooks in the ROM copy, one page for variables at slot 0 while a hook runs (the game's OUTs to 0x7FFD put slots 0 and 1 back).
- Whole recording, 36,352 frames: 16,240 pictures, 101,758 figures: no difference; registers with R and all memory equal at every hook, inside the ball plotter too. Only the aeroplane's last column at the right edge, which the original shows at the left edge a row lower for two passes, is gone.
- Forced: lost life, game over, time over, pause, two players, random keys, the aeroplane at 142 places, a clear with 128 sprites on, a stage's start with the pattern memory spoilt; 14 broken builds caught.
- Sprites are ready 37 lines after the interrupt at the latest (figures' first line: 71).

## Painted scenery (1.1, 1.2)
A menu line, off at the start; the paintings (`NEXCLASH_PAINTINGS`) go into a pack. How: the heads of `nexclash/pang_painted.py`, `asm/pang_pack.asm` and `asm/pang_hooks.asm` (PAINTED); docs/formats/NXB.md. Without the line the hooks are 1.0's bytes.
- Layer 2 lies between ULA and sprites; the game draws on underneath, so its memory, registers and time stay its own.
- Outside the stages: title, map, bonus page (three) and ending have pictures of their own, known by the colours the game clears with (A at 0x72B7: 0x45 title, 0x0E map or bonus page, 0x47 stage, 0x33 ending). The border, blue in the game there, is black; with the line off it stays blue.
- Proof: five recordings whole (stages 1 to 51 and the ending, 143,242 frames), clash fix alone and painted: every picture, every dot of Layer 2: no difference. Forced: a second player (joining, either one's last life), title and map after GAME OVER, three bonus pages, the ending to its end, a stage's last digits, the start with a whole and a damaged pack; 26 broken builds caught. From the Browser: all 51 stages, every page, a second game.
- 1.2: the opening picture (Ocean, PANG, Arc Developments), shown once, before the title: the start-up reads it first and shows it until the painted title is there, 75 frames. The game's own lies under it, black until the pack is read, and is seen if the painted one does not come.
- Time: a pass still takes two frames (two players too); its hooks 8,900 T at most. A stage starts 6 frames later than the original's 80, a page's picture is there in a quarter of a second at most.

## Atari ST music (1.3)
A line of its own, off at the start: the ST version's tunes (Tony Williams; the SNDH archive's Pang.sndh) on the second AY, the game's own silent, its effects on the first. How: the heads of `asm/pang_music.asm` and `nexclash/pang_music.py` (`NEXCLASH_MUSIC`: the kept trace).
- Tune k there is tune k of the 128K game. The game's own order: title 10, map 7 (the very first one silent), bonus page 11, last 50 seconds 5, GAME OVER 9, ending silent. Its places (0xC1C2 in bank 4): MT FUJI 1, MT KEIRIN 2, EMERALD TEMPLE 3, ANKOR WATT 4, AUTRALIA 5, TAJ MAHAL 8, LENINGRAD 12, PARIS 13, LONDON 14, BARCELONA 15, ATHENS 16, EGYPT 17, KENYA 2, NEW YORK 5, MAYA 9, ANTARTICA 15, EASTER ISLAND 17.
- Quirk of the original: it looks the place up by the stage's number in its block of the tape (0x6FDA, 0 to 11), so only 1 to 4 are heard, and with two players it asks for silence. Ours: every place has its tune, with two players too.
- Ours too: MAYA has 6. The table's 9 there is the jingle of GAME OVER: it ends after 4.8 s and would leave the place silent up to the last 50 seconds; 6 has no place in the game and goes round every 10.2 s. One entry: `OURS`.
- Number 51: hit as the last balls go, the original too plays EASTER ISLAND again up to GAME OVER, without its ending: tune 17, and the game's own picture.
- Pause: the game goes on calling its driver: the tune plays on as the original's does. G + H: that menu knows the first AY only, so the second falls silent right before it (0x5EB7); the tune goes on behind it.
- 10 and 16 begin anew after 9,216 and 7,987 frames.
- In GET READY, pause, a stage's end and GAME OVER a tune, the game's own too, stands still 1 frame in 9 to 15 (with the line 8 to 12): the game waits there by counting (0x642B, 0x7040), interrupts off, a little over a frame. In play a pass calls the driver twice in its two frames.
- Proof (`pang_music_check.py`): every frame of the 17 tunes through the player; at each call of the driver both codes from one state: registers with R, all memory, slots, speed, the first AY without its tune, the second against the tune the place is due; five recordings, 29 forced scenes, 22 planted faults caught; its bytes the same beside every other line.
- In the patch: four lines besides the clash fix are the most, so the ball colours are one, "Ball colour" (off, yellow, magenta); a line cannot add banks, so every build of the set lists 41 to 43, empty.
- Room: pages 81 to 87; the hook and 256 noughts over the ROM copy's keypad code, 0x3B00-0x3CFF (five recordings: not used).

## Lessons
- [local: the outline option as a second build] worked: made from the first build's patterns; one picture table for both.
- [kb lesson.check-patch-sites-for-self-modification] failed: two planned hooks stood on LD SP,nn whose operand the game writes itself (0x7296, 0xC758): the JP's address would have been overwritten; moved to the JP NZ before each
- [local: a ball that is hit takes its item from R inside the plotter] failed: R was right after the hooked call and wrong inside it; seen only when every call was checked, not one in fifty
- [local: this game's pass nearly fills its two frames] worked: the game's own sums, not its drawing, at 28 MHz pay for the hooks; measured with memory waits, two players and ten balls
- [local: verifying a 128K game with paging] worked: replay with the data patches only in the fast simulator, and at each hook both codes from one state in the slow one
- [local: applies to this release folder only] worked: the listed tape has a coded loader that the raw block proof cannot read; another tape of the same release in the folder proves the recording.
- [local: the rope was looked for among the plotters] failed: it is written into the operands of the compiled picture; found by drawing all other figures over the clean view and looking at what was left. Cost: ten minutes. Sign: a figure that no plotter call explains.

- [local: this game prints the clock's tens with a 9 only] failed: the panel's numbers, drawn from the clock's value, were wrong at 0:60, where the game leaves the old tens (it prints them with a 9 only); the comparison with the original's screen at every flip found it at frame 4080
- [local: TIME OVER comes without a flip] failed: the last second stayed at 0:01 in the painted panel; the panel is compared at a text as well
- [local: a recording begins in the middle of a stage's start] failed: with balls behind GET READY the verifier's model cut them another way than the patch (recording 4, its first 59 pictures); it now follows whether the hook that paints the stage has run, not whether the frame is on show
- [local: a stage ends without a flip] failed: the last two score digits (or the clock's) stayed old for two seconds, 100 frames and the wipe: the game prints them in its last pass and flips no more. Only whole recordings showed it (1, 3 and 4 of five; not the one the engine was made with, nor any forced scene). Now drawn at 0x63E2 and, after a lost life, at the wipe's first step; two forced scenes hold it. A painted panel is to be checked at a stage's end, at a text and at a lost life, not in play alone.
- [local: one recording for the verifier] failed: its model drew the aeroplane's last column wrong when it leaves a third of the screen's last row; seen in another recording, 2 pictures; the patch was right

- [local: which page has which tune] failed: the title was taken for silent and the ending for the page with tune 10, from the code alone; the running game says the reverse. A table of scenes is read off the running game.
- [kb lesson.negative-control-must-reach-path] failed: the fault "the game's own music is heard" was not caught: the check's AY took the port 0xFFFD only, the game's OUTI writes with B one less. A model decodes ports as the machine does.
- [local: a table that the game never reaches] failed: its entry for MAYA is a jingle that ends; seen only in a recording's count of silent calls. Such data was never heard by its makers: play all of it through
- [local: a table read by the stage's number] failed: the number goes to 51, one place past the table, and noise came from the second AY; found in the emulator by a script that took the balls away late, not by the five recordings. Such an index is held to the table's length, with a scene of its own
- [local: a proof was run through a script of its own, with kept states] failed: run by `auto`, from the states the recording gives, it stopped at a fault that runs wild and asked for three AYs before the driver's first call. A proof is run once the way it ships.
- [local: a scene for the 50 second tune had stage 14, whose own tune is 5] failed: the fault could not show; the scene now has a place with another tune
- [local: a page can be on show while the start-up writes the frame's colours] worked: the opening picture has pages and a palette the start-up leaves alone until the first stage; the frame's colours come then, as after every page

## Friction
- reuse: [local: painted scenery and music; nxb_reader, ymtune and hlib_speed taken as they are; ymplay is new and shared]
- retries: [local: at the painted panel; cost 3 rounds; the numbers were compared in play only, and were wrong at 0:60, at TIME OVER and at a stage's end]
- environment: [local: at the rules check; cost 1 round; the bare numbers in the new assembly were seen only when the pull request was made ready, because the rules check had not been run after each version]
- hand-rolled: [local: at the music; cost 1 script; a table of scenes read off the running game, for which tune is heard where]
- scratch: [none: no scratch script was kept]

## Technique use
- patch.scratch-redirect: helped
- patch.display-atomic-switch: helped

## Lesson use
- lesson.outline-is-paint-not-code: used
- [none: no shared lesson read beyond the survey's list]

## Stage log
- 2026-12-23 stage 0 (intake: survey, gate, notes).
- 2026-12-23 stage A1 (design: plotters write into the ROM, sprites shown at the screen flip, ropes kept out of the compiled picture).
- 2026-12-23 stage B1 (hooks, engine, whole recording without a difference).
- 2026-12-24 stage B2 (verifier, forced scenes, look, record, balls bright white; passed): survey skipped: survey done at stage 0, kept in the run folder.
- 2026-12-26: outline and colours are paint; default build as before.
