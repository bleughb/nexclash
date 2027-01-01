# saboteur_ii (48K, ninja infiltrates base, scrolling rooms, fights guards)

## Next session
Stage: B2 passed, beta 1.0. Next: a test on a board. Inputs: saboteur_ii.z80, saboteur_ii.rzx (95,723 frames).

Techniques: none (A1: no eligible card; the renderer leaves the figure layers out)

## Snapshot and start (0b)
48K, PC 0x0039 (ROM IM 1 handler, BASIC loader running), IM 1, DI, SP 25052 (0x61DC), border 0. BASIC `RANDOMIZE USR 25100`; plain-.nex boot: converter default tail, simulated boot OK. Input tape is a 128K TZX; the recording is the 48K build (BASIC line 5 SAVE "SAB2 48K"): machine by content, 48K.


## Suitability and coverage (stage 0)
- Moving figures: likely (pixels redrawn through 97% of analysed time). GATE: CHECK, 13 CALL sites to screen writers never reached by the first 15000 frames.
- Open call 29702 -> 39830 (0x7406 -> 0x9B96): none. the survey guesses plotter (read the code), 38912 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 3 bytes away at 29705 (0x7409); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0x9B96 is the text/HUD character printer (font 0xF089, store 0x9BA8 LD (DE),A), it draws no figure, untouched by the build (Default 2)
- Open call 30437 -> 39830 (0x76E5 -> 0x9B96): none. the survey guesses plotter (read the code), 38912 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 3 bytes away at 30440 (0x76E8); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0x9B96 is the text/HUD character printer (font 0xF089, store 0x9BA8 LD (DE),A), it draws no figure, untouched by the build (Default 2)
- Open call 34754 -> 39830 (0x87C2 -> 0x9B96): none. the survey guesses plotter (read the code), 38912 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 11 bytes away at 34765 (0x87CD); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0x9B96 is the text/HUD character printer (font 0xF089, store 0x9BA8 LD (DE),A), it draws no figure, untouched by the build (Default 2)
- Open call 37073 -> 61340 (0x90D1 -> 0xEF9C): none. the survey guesses plotter (read the code), 7216 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 3 bytes away at 37076 (0x90D4); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0xEF9C shocks the energy bar (XOR in place, 0xEFB4 LD (HL),A), untouched by the build (Effects)
- Open call 37154 -> 39830 (0x9122 -> 0x9B96): none. the survey guesses plotter (read the code), 38912 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 16 bytes away at 37170 (0x9132); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0x9B96 is the text/HUD character printer (font 0xF089, store 0x9BA8 LD (DE),A), it draws no figure, untouched by the build (Default 2)
- Open call 40232 -> 61340 (0x9D28 -> 0xEF9C): none. the survey guesses plotter (read the code), 7216 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 5 bytes away at 40227 (0x9D23); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0xEF9C shocks the energy bar (XOR in place, 0xEFB4 LD (HL),A), untouched by the build (Effects)
- Open call 43975 -> 61340 (0xABC7 -> 0xEF9C): none. the survey guesses plotter (read the code), 7216 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 16 bytes away at 43959 (0xABB7); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0xEF9C shocks the energy bar (XOR in place, 0xEFB4 LD (HL),A), untouched by the build (Effects)
- Open call 44096 -> 61340 (0xAC40 -> 0xEF9C): none. the survey guesses plotter (read the code), 7216 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 5 bytes away at 44091 (0xAC3B); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0xEF9C shocks the energy bar (XOR in place, 0xEFB4 LD (HL),A), untouched by the build (Effects)
- Open call 44383 -> 39830 (0xAD5F -> 0x9B96): none. the survey guesses plotter (read the code), 38912 pixel / 0 attribute bytes; machine search: 794403 frames explored from 10 start(s); nearest code run: 18 bytes away at 44401 (0xAD71); prompts answered: 18. Disposition: fallback: the original look is drawn there: 0x9B96 is the text/HUD character printer (font 0xF089, store 0x9BA8 LD (DE),A), it draws no figure, untouched by the build (Default 2)
- Open call 60756 -> 60780 (0xED54 -> 0xED6C): none. attribute-only: draws no pixels; no machine search reached it. Disposition: fallback: the original look is drawn there: 0xED6C writes attributes only (no pixels) and no site of the build patches or redirects it, so the colours it sets reach the ULA as in the original
- Machine-played calls: 4 (recording: aim.rzx, played_by machine; listed in survey/open_calls.json; a person's recording upgrades them)
- Decision: suitable


## Observations (basis; scope: this recording)
- observed: 39891 (0x9BD3) writes 96% of pixel bytes (573 B/call, no block copy), reads 0x9E00-0x9E7F and 0xDB80-0xDBBF; 39830 (0x9B96) is the small-cell plot called from 36 sites; 61340 (0xEF9C), 61344 (0xEFA0), 58531 (0xE4A3) are further writers. Back buffer yes; clash NONE (0.1%); 15000 interrupts in 15001 frames, IM 1.
- inferred: 0x9BD3 may be a copier or renderer, not a figure plotter (lead only, unproven).
- unknown: engine (no detector, stage 1); whether the game waits for interrupts; what the 14 open calls draw; the rest of the recording after frame 15000.


## Build (rebuilt 2026-12-27)
- The B1 build of 2026-12-20 was given up: it cut the maps into 2 x 2 blocks at run time (nothing to paint, no room for an outline), its palette followed the heroine's ink, and with the interrupts off for up to 32,000 T it lost some of them. Its pictures were the right way round (the mirror flag turns a picture when not 0, as in the game's 0x9E24).
- Pictures (6 x 7 cells, 8 bytes a cell, ink only; the game's mask is the ink and one dot at both sides, inside the cell, table 0x700C): 26 of the heroine (0xA807-0xAB12, several one over the other; 0xA951 runs with four pairs of legs from 0xA97B and two looks of cell 15, 0x9B10; 0xAA17 has two looks of cell 23, 0xB822), 8 of the guard (0xD9BD-0xDB3A), 5 of the puma (8 x 3 cells, 0xDA0E-0xDA56 and 0xDB64), thrown things (codes 210-213, 218-223), bats (224, 225), flame (guards' codes 163-165), glider (11 x 4 foreground codes, 0x9A20) and motorbike (11 x 5, 0x7D91 standing, 0x7DC8 with its rider). 57 pictures, 608 4-bit tiles, made at build time, both ways round, in pages of the .nex.
- Places: heroine: picture 0x96FD, place 0x96D5, column and row 0x96D3 (signed), mirror flag 0x96F4. Guards and pumas: 101 records of 12 bytes at 0x91CB; the build keeps what goes into the stamp at 0x8D5A. Flames: kept at 0x8C6F, ten cells from there. Thrown things and bats: six of 7 bytes at 0x919F, taken when the map holds their cell.
- Glider and motorbike stand in the foreground map 0x668C, which every pass keeps. Their cells are taken out of it while the renderer runs and put back before the figures are made: the motorbike in the last eight rooms (0xD111-0xD118), the glider wherever its cells stand in its two top rows (rows 5 and 6, each cell at its own column of the picture), so also in the rooms she flies on through after the first (0xCDC2). Their pictures are the original's own dots: nothing filled, no outline, the gaps between ropes show what is behind; the glider's yellow is the screen's own normal yellow. Elsewhere the original draws them, looking the same.
- Room: description pointer 0x772E, map row 0x96D7, map column 0x96D8; drawn into the maps by 0x76B9 on, the scenery map is 0x644C.
- Hooks: 0x879E (a new room: sprites off, renderer), 0x90A3 (each pass: renderer, figures), 0x8D5A, 0x8C6F, 0xE958 (menu), 0x7345 (screen cleared), 0x9944 (white flash of the last flight): sprites off; the renderer's three figure layers jump past the drawing (0x9C5C, 0x9C9F, 0x9D3E; 0x9D35 no colour), their own rules stay (the shock of a flame 0x9D28, her touch of live scenery 0x9D1A). Entries: 107 bytes in the ROM's free range 0x386E (alt ROM image), the rest in a page of its own at slot 0, tile pages at slot 1. The game's RAM holds nothing else.
- Interrupts are on at every pass of the recording (11,244) and stay on: the page at slot 0 hands each one to the ROM's routine and comes back; the unit cases put an interrupt every 977 and 1,733 instructions into the hook, and the ROM's count must hold them all. So the hooks stay on the game's stack and leave IY alone.
- A covered part takes its outline and inside with it: a dot of 2 or 3 beside a covered dot of the figure shows only when it touches a body dot that is on show (8 neighbours); the covered dots that count are the body's and those beside an outline dot that touches no body dot. Before: 479 of 11,244 passes (53 rooms, 2,184 dots) showed such dots. The hook trims a tile only where something covers its window of 18 x 18 dots, from two planes a tile (128 bytes, pages 38-47); glider and motorbike are not trimmed, and their cells cut but trim nothing: trimming the rider on every bike tile cost 7 % (1.081).
- What is in front: the foreground map cuts every figure with its own mask (the glider's and motorbike's cells too), codes from 228 on whole; scenery codes from 199 on hide figures (the game's stamps leave those cells out). Order: guards 1, flames, guards 2, heroine, thrown things and bats, glider and motorbike.
- Tiles go to the half of the pattern memory that is not on show; the 64 sprites change in one run, below the play area when the time allows. At most 35 at once in the parts replayed.
- Two in one map: a room has at most two guards or pumas (from the 101 records' stretches of rooms: 238 rooms; 1 + 1 in 106, two in the same map in row 16, rooms 12 to 14, guards 99 and 100). There the original goes wrong: a map has one turned flag (0x9687, 0x9688), so the first guard's cells are turned as the second one's, and 0xAB13 writes empty cells too, so the later one wipes what it covers. The build keeps a record for each stamp (room for 4) with its own side and its flame, and draws each whole, the later one in front. Seen in 28 passes (frames 52,519-53,682).
- Time: a figure's cell takes 2,398 to 3,925 T of the renderer (measured cell by cell), a foreground cell 628; the hook counts the drawn cells of the three maps, picture known or not, and waits out what it does not use (less eight lines and four a stamp for its own work): 1.0027 of the original's time over the first 6,000 frames (the trim costs 0.0015 of it), 1.035 in the motorbike's rooms (1.012 before; the trim of the scenery under the bike).
- R: the game draws its chances from it (LD A,R at 0x898C, 0x89C4, 0x8A57, 0x8B11, 0x8BE5). Every hook leaves it as the original has it: R read before and behind the renderer, and for each cell left out its fetches (61 or 93 a guard's, 39 or 71 hers, 82 one of glider or motorbike; 2 less at her colour, but not in a flame). An interrupt in a hook adds the ROM routine's own fetches, no more; in which pass it falls depends on time, so a run may still differ from the original's as two runs of the original do.
- Operands the renderer writes in the loops left out (0x9C84, 0x9CC8, 0x9D5A, 0x9E38) get the original's last value.
- New feature: Heroine, guards, pumas and bats have an outline
- New feature: Motorbike and glider without blue squares round them
- New feature: No red or yellow square on the puma's head
- New feature: Two guards close together: both whole, not scrambled

## Look
- Player colour: game ink 0, bright 0: black: the ink 0x9D34 is 0 in all 11,244 passes of the recording; under current the game gives her another ink each pass (2, 3, 5, 6 or 7), and red in the last flight: the build follows with a palette row each
- Figure colours: fixed: heroine, guard, puma and bat black, as in the original (ink 0); lines and outline dark white for the heroine and the bats, yellow for guard and puma: it reads on every wall they stand on in the recording (63 rooms; main colour green in 27, blue in 36, yellow in none; of 41,158 cells 22,377 green, 17,547 blue, 474 white, 299 yellow, 236 cyan, 209 red, 16 magenta), and tells them from the heroine; green, the first choice, vanished on the green walls; thrown things white (the game's own rule against the night sky, 0x9CFC), flames red and yellow by turns (0x9B5C), the motorbike black, red and cyan, the glider normal yellow and black, from their own cells' colours (no outline on either)
- Figure outline: mask: 1 pixel up, down, left and right, where the drawing ends; needed: black figures cannot be made out in the caves and at night. NXC option `No figure outlines`, off
- Figure without outline: yellow glider: the game draws it in its own yellow, read on every wall it crosses
- See-through effect: no: solid; closed gaps up to 24 dots belong to the figure, gaps the drawing leaves open show the scenery; glider and motorbike: the original's own dots, no gap filled
- Attribute squares: none left: the figures' cells keep the scenery's colours; glider and motorbike lose their blue squares, the puma its flame-coloured one
- Paint names: ninja, guard, puma, thrown, bat, flame, bike, glider: body 1, inside 2, outline 3, entries 4-15 free (12; the motorbike's red is 6, its cyan 12). Pixels: KIND:picture:line,byte; the turned picture follows. The flame's yellow and her five inks under current are palette rows of their own over the same tiles
- Visible colour cells: method: each cell a figure stands in, its dots or colour in the screen memory: build 0, original 15,974 of 15,975 in the parts replayed

## Pace
- Pace start: 74-80:K; 130-136:S; 300-306:SPACE
- Pace keys: m,n
- Pace pass: 0x90A3
- Build's own bytes: 0x9E44-0x9E4C: written by 0x9C2D-0x9E0C; read by 0x9C5C-0x9DAF: the renderer's cell in hand, made anew for each cell; the figures are left out of it
- The main loop has no HALT: the hook's time above is its pace (at least 0.99 worked out).

## Patch plan (STANDARD 4-5)
Proven at A1 (disassembly + `scan --writers` over frames 0-6000 of the recording, layers 0x644C-0x6F8B): the survey
lead "0x9BD3 copier" is wrong and "0x9B96 small-cell plot" is wrong. The game keeps the 18x32-cell play area as tile
layers of 576 bytes and one renderer composes each flagged cell; figures are 6x7-cell blocks of tile numbers (48x56
pixels) placed on the cell grid, never at pixel positions.
- Routine 0x9BD3: figure plotter. Evidence: 0x9DA7 LD (HL),A
- Routine 0xAB13: back buffer writer. Evidence: 0xAB51 LD (HL),A
- Routine 0xB734: back buffer writer. Evidence: 0xB76A LD (HL),A
- Routine 0xA7BC: rectangle filler. Evidence: 0xA7C5 LD (HL),255
- Routine 0x9B96: character printer. Evidence: 0x9BA8 LD (DE),A
- Routine 0xEF9C: other. Evidence: 0xEFB4 LD (HL),A
- Look moment 1: the glider comes in at the left, the heroine black with a grey line; moon, panel, timer the same.
- Look moment 2: glider half out at the right edge, one pass apart; cut clean.
- Look moment 3: glider whole; same row, one pass apart.
- Look moment 4: as moment 3.
- Figure plotters: none: one renderer composes scenery and figures of a cell in its own 8 bytes
- 0x9BD3 role: play-area renderer; per cell flagged in 0x620C it builds 8 pixel bytes + 1 attribute in 0x9E44 from scenery 0x644C (tiles 0xDB8E, 9 bytes), guard layers 0x6B0C and 0x6D4C (tiles 0xD39D, generated mask via 0x700C, mirror via table 0x5B80 in 0x9E24), player layer 0x68CC (tiles 0xF361) and foreground layer 0x668C (mask+data tiles at 0x9E4E, drawn last), then writes the cell to 0x4000 and the attribute at 0x9DAF LD (DE),A. Figure ink goes into the scenery attribute (AND 248 then OR colour; guards 0 unless tiles 164-166 take the flash colour 0x9B5C, player colour from 0x9D34).
- 0xAB13 role: figure block writer, 6 wide x 7 high tile numbers into a layer at cell offset (0x96D5); a cell is skipped where the scenery tile is 199 or above (the game's depth rule). Callers: player 0x970C (layer 0x68CC), guards 0x8D5A (IX table, layer 0x6B0C or 0x6D4C by IX+9 bit 7). 0xB734 is the same writer mirrored (facing left, entered from 0xAB1D).
- 0xA7BC role: clears the figure layers 0x68CC-0x6F8B to 0xFF before figures are written again. 0x9B96 role: text/HUD printer (font 0xF089; the score at 0xE4A3 prints through it). 0xEF9C role: shock on the energy bar, XORs its cells below the play area in place (called from the renderer at 0x9D28).
- Defaults: 1 every figure a sprite, glider and motorbike too; 2 scenery, HUD, score and text stay on the ULA; 3 depth from the game's own rules; 4 one fixed colour a kind; 5 sprites off on menu, cleared screen and while a room is drawn.
- Default 1: met: a pass with a figure in the maps and no sprite is counted and fails the verify: 0.
- Default 2: met: the play area's memory is the bare scenery, all other memory the original's at every hook.
- Default 3: met: maps' order, hiding cells and the foreground's mask, checked against the original's own screen.
- Default 4: met: one fixed colour a kind, a palette row each (heroine, guard, puma, bat black); only the game's own changes of ink are followed; none is read from screen cells.
- Default 5: met: new room, menu, cleared screen and white flash switch the sprites off; at the frames' ends no figure stands where the original no longer shows it.
- Effects: the shock on the energy bar 0xEF9C stays as the original (ULA).
- Design asks: effects, see-through, colour differs, unconvertible
- Chosen: none: knowledge.py eligible lists 0 eligible cards (16 deferred, 4 excluded: mem.hook_page_slot_free false); the game is a cell-layer renderer with grid-aligned figures, so the design is a game-specific renderer hook (lesson.grid-blocks-no-plot-hooks: no pixel plot hooks needed). Rejected: patch.xor-overlay-keep-ula (render.composition.xor false: figures are masked AND/OR into the cell at 0x9D60/0x9D66, not XORed), patch.attribute-shadow and patch.xor-shadow (excluded, no free hook page slot).
- Blitter evaluation: not used because the renderer writes single cells byte by byte (0x9DA7, 0x9DAF), there is no rectangular block copy to replace; sprite pattern uploads may use plain zxnDMA to port 0x5B with an OUT loop as the no-blitter fallback, decided at B1 (docs/DDMA.md).
- Approved: not yet (stage 0)
- Approved by standing answers of 2026-12-19 (sha256 f129cded7385b0fcb5321e7527c78cff9994be034b385536cf19f647b23c563c): 2026-12-19, "your list is good"
- Speed revisit: 2026-12-28, pace 0.9955 (emulator) is below 1.00 of the original: it passes the 0.96 minimum, but the hooks are to be made faster when next open
- Look: agent-judged 2026-12-28, checklist a-h passed (a, b, c, d, e, f, g, h); c not judged: holes in 2 figure(s) the original never shows in the same place and pose (frame 907 (build frame 905): 14 open pixel(s) at (221, 58)); d not judged: which figure is in front: no overlap at any moment tells it; h not judged: the gaps of 5 of 8 figure(s), never told from the scenery in the sprite's place and pose (first frame 907 (build frame 905) at (223, 69)); 4 moments, pace 1.00 (emulator); defer-to-owner (the owner may overturn it)
- Look owed: 2026-12-28, B2 passed on the agent-judged look (4 moments, pace 1.00 (emulator); pictures in the run folder's look/); B3 waits for the owner's look; the owner's `- Look: YYYY-MM-DD, pass: <their words>` line clears it

## Lessons
- [none: nothing failed at the survey stage] failed: none
- [none: no new technique this stage] worked: none
- [local: the sprite blocks follow the game's own cell grid] worked: figures are tile numbers on an 18 x 32 cell grid, so the build cuts each figure layer into fixed 2 x 2 cell blocks (one 16 x 16 sprite per non-empty block) after the renderer runs; no per-figure tracking, no hook in 0xAB13/0xB734; the first auto passed (184 renders, 831040 pixels, 4 of 4 negatives); warning sign that it fits: figures never at pixel positions
- [local: per-cell figure stores turned into NOPs] worked: six stores (pixel byte and cell ink, per figure layer) became NOPs, the model run (original with those NOPs) matches the patched memory exactly, and the sprite layer over the patched screen equals the original pixels in every composed cell
- [local: SkoolKit models the LD A,I interrupt window but the verifier runs no interrupts] failed: 3 of 3524 renders ended with IFF off after the hook: both HLIB_IFF_DI reads fell in SkoolKit's interrupt window; fixed in the verifier (patched machine int_active = 0), hook unchanged; cost 2 runs; warning sign: a register 26 mismatch only, on rare frames
- [local: a cell renderer taken for a copier] worked: A1 read the survey's top screen writer 0x9BD3 and found a cell-layer renderer, not a copier, and 0x9B96 a text printer, not a figure plot; `scan --writers` over the five 576-byte layers named the player (0x68CC), guard (0x6B0C/0x6D4C) and foreground (0x668C) layers in one run; cost 1 scan (6000 frames); warning sign: one writer with 96% of pixel bytes and no block copy

- [local: a verify that asks the game's stamps, not its maps alone] worked: the pictures' codes, place and side are taken from what goes into the stamp, must fill the maps cell for cell, and the maps on the bare scenery must be the original's screen; it found the heroine drawn while a room is still empty of her, the foreground table read two codes off, and outlines at the edge for figures wholly outside, each in one short run.
- [local: interrupts kept through a page at slot 0] worked: the page's byte before 0x38 switches the ROM back in, so its routine runs on; its RET lands in the alt ROM image, which switches the page in again. No interrupt off, none lost; it asks for the game's own stack and an untouched IY.
- [local: a figure in the foreground map] worked: its cells are blanked only while the renderer runs and put back, so nothing the game reads changes and no stamp needs a hook.
- [local: one record a map for what the game stamps into it] failed: 28 passes of the whole recording had two guards in one map; the recording's parts replayed before had none. The game's own table gives the most a room can hold: count it there before sizing a list. Warning sign: a map or layer that several figures share.
- [local: R kept when the renderer runs shorter] worked: fetches counted per cell left out, checked with an interrupt at every instruction of a pass; the first count missed a thrown thing in front of a flame against the sky, found by the recording, now a unit case.
- [local: work before the renderer at the game's clock] failed: the 160 cells of the motorbike's rows were searched at 3.5 MHz: 1.072 of the original's time in its rooms; at 28 MHz 1.012.
- [local: play pictures need the finished builds and keys timed from the program's start] failed: builds straight from build() (no automap step, no record's ROM) hung at the menu in JNext; on the finished builds keys 300 to 700 frames late missed the menu, which leaves for the high scores after about 480 frames. Use the full command's files and count Pace start from the program's start (a .nex starts on JNext's frame 500). Warning sign: a menu dead even to P.
- [local: the glider is a sprite in one room and drawn by the game in the next] failed: filled and outlined there, and the check used the same picture maker, so it agreed. A rule against the original's screen and one look in every room cured it.
- [local: cut by front scenery took the body only] failed: the outline is baked into the pictures, so covered parts kept their outline and the model cut alike. The verify now asks the rule.
- [local: figures of 8 x 8 cells from a code list] worked: the maker makes the tiles as drawn; the setup makes the turned tiles and both 1-bit planes from them (asm planes:), so no picture data stays in the file.

## Friction
- reuse: [none: nothing reusable seen]
- retries: [local: start keys that stopped at the briefing] the first start keys did not reach play, one more key found by a replay; no attempt lost
- environment: [none: survey and aim run slow when many games share the machine; the first check hit its 540 s limit twice (exit 124, no attempt counted)]
- hand-rolled: [none: notes filled by hand as the stage says]
- scratch: [none: no scratch scripts kept]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- lesson.grid-blocks-no-plot-hooks: helped; figures are 6x7-cell tile blocks on the grid, so the design hooks the renderer's layer steps, no pixel plot hooks

## Stage log
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-20 stage A1 (design, bulk): renderer 0x9BD3 and block writer 0xAB13/0xB734 proven; Chosen none (0 eligible cards).
- 2026-12-20 stage B1 (bulk): sites table, render hook (alt ROM + state page), six figure stores NOPed; plain and sprite .nex boot OK; auto --quick 2000 PASSED.
- 2026-12-27 rebuilt on the current rules: ready-made paintable pictures, glider and motorbike as sprites, outline as data, interrupts kept, time given back; 20 planted faults.
- 2026-12-28 two guards in one map drawn whole, time counted from the maps, R and the left-out loops' operands as in the original; whole recording clean; 24 planted faults; start keys corrected (a key after the briefing).
- 2026-12-28 glider as the original in every room (yellow, no fill, no outline, gaps see-through); outline and inside of covered parts off; 26 planted faults. Sprites 18e99bf23b1206b18d4d02b3f6bcc34e, plain 17328885b014a92c03b1f9d06b99fbb8; emulator pace 1.0056.
- 2026-12-28 stage B1 and B2 passed; whole recording verified; JNext and OverSpec looked at.
- 2026-12-31 1.1: tiles and planes are made at start-up from the player's own copy (about 2.9 s before the menu).
